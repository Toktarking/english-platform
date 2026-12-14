"""A1 calendar plan vs early completions. Local learner dashboard only.

Rules:
- The first recorded A1 plan fixes the calendar anchor.
- Each next calendar day is assigned the next Grammar+Vocabulary bundle,
  even if those tasks were completed on an earlier date.
- Opening/finishing future bundles early never shifts the calendar anchor.
- Extra lessons are those assigned to later calendar days that were
  actually completed on the selected date.
- Future calendar days do not receive a tick before their date arrives.
"""
from datetime import timedelta

from django.utils import timezone

from grammar.a1_course_view import curriculum
from grammar.models import (
    A1DailyPlanSnapshot,
    A1VocabularyPracticeProgress,
    GrammarLessonProgress,
    GrammarLesson,
)

SESSION_KEY = "a1_pinned_learning_day_v1"


def step_key(item):
    kind = item.get("kind")
    number = int(item.get("number", 0))
    if kind not in ("grammar", "vocabulary") or number < 1:
        raise ValueError("Некорректный шаг учебного плана A1")
    return ("g" if kind == "grammar" else "v") + ":" + str(number)


def calendar_day_number(anchor_date, anchor_number, day, total_days):
    """Pure helper: calendar time, NOT count of unfinished lessons."""
    number = int(anchor_number) + (day - anchor_date).days
    return number if 1 <= number <= total_days else None


def calendar_assignment(user, study_days, on_date=None):
    """Immutable calendar slot for a user/date, irrespective of early progress."""
    on_date = on_date or timezone.localdate()
    saved = A1DailyPlanSnapshot.objects.filter(user=user, date=on_date).first()
    if saved:
        number = saved.learning_day
    else:
        anchor = (A1DailyPlanSnapshot.objects.filter(user=user)
                  .order_by("date", "pk").first())
        if anchor:
            number = calendar_day_number(anchor.date, anchor.learning_day,
                                         on_date, len(study_days))
        else:
            # First calendar date starts with Day 1, regardless of early progress.
            # A lesson completed today is NOT a reason to reassign today to Day 2.
            number = study_days[0]["number"] if study_days else None
    if number is None:
        return None
    return next((d for d in study_days if d["number"] == number), None)


def ensure_day_snapshot(user, selected_day, on_date=None):
    """Record the *calendar* minimum once; never overwrite for extra study."""
    if not selected_day:
        return None
    on_date = on_date or timezone.localdate()
    keys = [step_key(item) for item in selected_day["steps"]]
    if not keys or not keys[0].startswith("g:") or len(keys) < 2:
        raise ValueError("Каждый учебный день A1 должен включать Grammar и Vocabulary")
    snapshot, _ = A1DailyPlanSnapshot.objects.get_or_create(
        user=user, date=on_date,
        defaults={"learning_day": int(selected_day["number"]), "required_steps": keys},
    )
    return snapshot


def ensure_profile_snapshot(request, study_days, today):
    """Profile visit must not skip a day finished ahead of schedule."""
    assigned = calendar_assignment(request.user, study_days, today)
    return ensure_day_snapshot(request.user, assigned, today)


def completion_events(user):
    """Completion DATE comes only from completed_at, never from updated_at."""
    data = curriculum()
    grammar_by_original = {int(g["original_order"]): g for g in data["grammar"]}
    vocab_by_number = {int(v["number"]): v for v in data["vocabulary"]}
    events = []
    rows = (GrammarLessonProgress.objects
        .filter(user=user, status=GrammarLessonProgress.Status.COMPLETED,
                completed_at__isnull=False, lesson__level="A1",
                lesson__order__in=list(grammar_by_original))
        .select_related("lesson"))
    for p in rows:
        definition = grammar_by_original.get(p.lesson.order)
        if definition and p.completed_at:
            when = timezone.localtime(p.completed_at)
            events.append({"key": "g:" + str(definition["number"]),
                           "kind": "grammar", "label": "Grammar " + str(definition["number"]),
                           "title": p.lesson.title, "day": when.date(),
                           "date_label": when.strftime("%d.%m.%Y"), "time": when.strftime("%H:%M")})
    for p in (A1VocabularyPracticeProgress.objects
        .filter(user=user, completed_at__isnull=False,
                lesson_number__in=list(vocab_by_number))):
        definition = vocab_by_number.get(p.lesson_number)
        if definition and p.completed_at:
            when = timezone.localtime(p.completed_at)
            events.append({"key": "v:" + str(definition["number"]),
                           "kind": "vocabulary", "label": "Vocabulary " + str(definition["number"]),
                           "title": definition["title"], "day": when.date(),
                           "date_label": when.strftime("%d.%m.%Y"), "time": when.strftime("%H:%M")})
    events.sort(key=lambda e: (e["day"], e["time"], e["key"]))
    return events


def credited_dates(user, today=None, *, events=None):
    """A pre-completed daily plan counts only from its calendar date onward."""
    today = today or timezone.localdate()
    if events is None:
        events = completion_events(user)
    events = {e["key"]: e["day"] for e in events}
    dates = set()
    for snap in A1DailyPlanSnapshot.objects.filter(user=user, date__lte=today):
        required = list(snap.required_steps or [])
        if required and all(events.get(key) is not None and events[key] <= snap.date
                            for key in required):
            dates.add(snap.date)
    return dates


def week_details(user, activity_week, today=None, study_days=None):
    today = today or timezone.localdate()
    if not activity_week:
        return [], []
    monday, sunday = activity_week[0]["date"], activity_week[-1]["date"]
    snapshots = {s.date: s for s in A1DailyPlanSnapshot.objects.filter(
        user=user, date__gte=monday, date__lte=sunday)}
    events = completion_events(user)
    by_key = {e["key"]: e for e in events}
    by_date = {}
    for e in events:
        if monday <= e["day"] <= sunday:
            by_date.setdefault(e["day"], []).append(e)

    # Assignments for the entire 25-day programme are stable and derived from
    # curriculum order, not the sequence in which tasks are actually completed.
    owner_day = {}
    for learning_day in (study_days or []):
        for step in learning_day["steps"]:
            owner_day[step_key(step)] = learning_day["number"]

    data = curriculum()
    original_to_new = {int(g["original_order"]): "g:" + str(g["number"])
                       for g in data["grammar"]}
    grammar_titles = {original_to_new[order]: title
        for order, title in GrammarLesson.objects.filter(
            level="A1", order__in=list(original_to_new)).values_list("order", "title")
        if order in original_to_new}
    titles = {**grammar_titles,
              **{"v:" + str(v["number"]): v["title"] for v in data["vocabulary"]}}

    shown_week, dialogs = [], []
    for item in activity_week:
        day = item["date"]
        snap = snapshots.get(day)
        required = list(snap.required_steps or []) if snap else []
        required_set = set(required)
        done_that_day = by_date.get(day, [])
        planned_rows, complete_count = [], 0
        for key in required:
            e = by_key.get(key)
            by_selected_day = bool(e and e["day"] <= day)
            if by_selected_day:
                complete_count += 1
            try:
                number = int(key.split(":", 1)[1])
                label = ("Grammar " if key.startswith("g:") else "Vocabulary ") + str(number)
            except (ValueError, IndexError):
                label = "Урок"
            if by_selected_day and e["day"] < day:
                state = "Выполнено заранее"
                time_label = "Заранее · " + e["date_label"]
            elif by_selected_day:
                state = "Выполнено"
                time_label = e["time"]
            else:
                state, time_label = "Не выполнено", ""
            planned_rows.append({"label": label, "title": titles.get(key, e["title"] if e else "Тема урока"),
                                 "completed": by_selected_day, "state": state,
                                 "time_label": time_label})
        # Extra = a task belonging to a LATER study day, finished today.
        # Previously assigned/overdue tasks are not incorrectly called "extra".
        extras = []
        if snap:
            for e in done_that_day:
                if e["key"] in required_set:
                    continue
                scheduled_for = owner_day.get(e["key"])
                if scheduled_for is not None and scheduled_for > snap.learning_day:
                    extras.append(e)
        extras_rows = [{"label": e["label"], "title": e["title"],
                        "time_label": e["time"], "state": "Сверх плана"} for e in extras]
        history_rows = [{"label": e["label"], "title": e["title"],
                         "time_label": e["time"]} for e in done_that_day]
        full = bool(snap and required and complete_count == len(required))
        if day > today:
            status = "future"
            message = "Этот день ещё не наступил. Возвращайся каждый день, чтобы огонёк не погас!"
        elif snap:
            if full and extras:
                status = "energy"
                message = "Все задания дня выполнены! Ты также прошёл дополнительные уроки."
            elif full:
                status = "complete"
                message = "Все задания дня выполнены!"
            elif item.get("learning_active", item["active"]) or complete_count:
                status = "partial"
                message = f"Выполнено {complete_count} из {len(required)} заданий дня."
            else:
                status = "pending" if day == today else "missed"
                message = "План ещё не выполнен." if day == today else "План этого дня не завершён."
        elif history_rows or item.get("learning_active", item["active"]):
            status = "history"
            message = ("Есть завершённые уроки, но дневной план для этой даты не был сохранён. "
                       "Показываем историю без выдуманной галочки.")
        else:
            status = "pending" if day == today else "missed"
            message = "Заданий пока нет." if day == today else "Завершённых заданий не найдено."
        shown_week.append({**item, "status": status, "date_iso": day.isoformat()})
        dialogs.append({"date": day.isoformat(), "date_label": day.strftime("%d.%m.%Y"),
                        "weekday": item["short"], "status": status, "message": message,
                        "learning_day": snap.learning_day if snap else None,
                        "completed": complete_count, "required": len(required),
                        "planned": planned_rows, "extras": extras_rows,
                        "history": history_rows, "has_snapshot": bool(snap)})
    return shown_week, dialogs
