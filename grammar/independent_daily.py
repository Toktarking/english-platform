"""Stable per-course calendar minima. Existing lesson progress is authoritative."""
from datetime import timedelta

from django.db.models.signals import post_save
from django.dispatch import receiver
from django.shortcuts import render
from django.utils import timezone

from grammar.independent_courses import (
    TRACKS, selected_track, track_data, track_rows, group_practice_key,
)
from grammar.models import (
    A1VocabularyPracticeProgress, GrammarLessonProgress,
    IndependentDailyPlan,
)
from vocabulary.models import (LessonPracticeProgress, LessonStudyProgress,
                               UnifiedGroupPracticeSession, VocabularyGroup)
from grammar import a1_week_history


def credited_dates(user, today):
    return a1_week_history.credited_dates(user, today) | set(
        IndependentDailyPlan.objects.filter(user=user, date__lte=today,
            completed_at__isnull=False).values_list("date", flat=True)
    )


def daily_state(user, track, today=None, *, create=False):
    """Read or pin the earliest unfinished lesson; no writes for reminders."""
    today = today or timezone.localdate()
    data = track_data(user, track)
    rows = track_rows(data)
    plan = IndependentDailyPlan.objects.filter(user=user, track=track, date=today).first()
    row = next((r for r in rows if r["key"] == plan.lesson_key), None) if plan else next(
        (r for r in rows if not r["completed"]), None)
    # Old deployments could pin a later lesson while earlier Practice was optional.
    # Reassign ONLY an unfinished plan if a missing prerequisite precedes it.
    # Never replace an already credited day.
    if plan and not plan.completed_at and row and create:
        preceding = rows[:rows.index(row)]
        if any(r.get("group_practice") and not r["completed"] for r in preceding):
            candidate = next((r for r in preceding if not r["completed"]), None)
            if candidate:
                IndependentDailyPlan.objects.filter(pk=plan.pk, completed_at__isnull=True).update(
                    lesson_key=candidate["key"], sequence_number=candidate["sequence_number"],
                    title=candidate["title"])
                plan.refresh_from_db()
                row = next((r for r in rows if r["key"] == plan.lesson_key), None)
    if not plan and create and row and row["available"] and not row["locked"]:
        plan, _ = IndependentDailyPlan.objects.get_or_create(user=user, track=track, date=today,
            defaults={"lesson_key": row["key"], "sequence_number": row["sequence_number"], "title": row["title"]})
        row = next((r for r in rows if r["key"] == plan.lesson_key), None)
    return data, plan, row


def record_completion(user_id, track, key, completed_at):
    if not completed_at or timezone.localtime(completed_at).date() != timezone.localdate():
        return
    today = timezone.localdate()
    # Never replace a different target or award credit for an extra lesson.
    plans = IndependentDailyPlan.objects.filter(user_id=user_id, track=track, date=today)
    if plans.filter(lesson_key=key, completed_at__isnull=True).update(completed_at=completed_at):
        return
    # A learner can finish the carried-over lesson after midnight without
    # having reloaded Home. Never credit yesterday or replace today's minimum.
    if plans.exists():
        return
    previous = IndependentDailyPlan.objects.filter(user_id=user_id, track=track, date__lt=today).order_by("-date").first()
    if previous and previous.completed_at is None and previous.lesson_key == key and selected_track(previous.user) == track:
        plan, _ = IndependentDailyPlan.objects.get_or_create(
            user_id=user_id, track=track, date=today,
            defaults={"lesson_key": key, "sequence_number": previous.sequence_number, "title": previous.title})
        if plan.lesson_key == key:
            IndependentDailyPlan.objects.filter(pk=plan.pk, completed_at__isnull=True).update(completed_at=completed_at)


@receiver(post_save, sender=GrammarLessonProgress, dispatch_uid="independent_grammar_daily")
def grammar_completed(sender, instance, raw=False, **kwargs):
    if not raw and instance.status == GrammarLessonProgress.Status.COMPLETED and instance.completed_at:
        if instance.lesson.level == "A1":
            record_completion(instance.user_id, TRACKS.GRAMMAR, instance.lesson.order, instance.completed_at)


@receiver(post_save, sender=A1VocabularyPracticeProgress, dispatch_uid="independent_a1_daily")
def a1_completed(sender, instance, raw=False, **kwargs):
    if raw or not instance.completed_at or not isinstance(instance.passed, dict):
        return
    classic = instance.passed.get("__classic__", {})
    cards = instance.passed.get("__classic_cards__", {})
    if (isinstance(classic, dict) and classic.get("completed") is True
            and isinstance(cards, dict) and cards.get("is_finished") is True):
        record_completion(instance.user_id, TRACKS.VOCABULARY_A1, instance.lesson_number, timezone.now())


@receiver(post_save, sender=LessonPracticeProgress, dispatch_uid="independent_a2_daily")
def a2_completed(sender, instance, raw=False, **kwargs):
    if not raw and instance.completed_at and all(getattr(instance, f"stage{i}_completed") for i in range(1, 5)):
        if instance.lesson.group.level.code.upper() == "A2":
            if LessonStudyProgress.objects.filter(user_id=instance.user_id, lesson_id=instance.lesson_id, is_finished=True).exists():
                record_completion(instance.user_id, TRACKS.VOCABULARY_A2, instance.lesson_id, timezone.now())


@receiver(post_save, sender=LessonStudyProgress, dispatch_uid="independent_a2_cards_daily")
def a2_cards_completed(sender, instance, raw=False, **kwargs):
    if raw or not instance.is_finished or instance.lesson.group.level.code.upper() != "A2":
        return
    if LessonPracticeProgress.objects.filter(user_id=instance.user_id, lesson_id=instance.lesson_id,
            completed_at__isnull=False, stage1_completed=True, stage2_completed=True,
            stage3_completed=True, stage4_completed=True).exists():
        record_completion(instance.user_id, TRACKS.VOCABULARY_A2, instance.lesson_id, timezone.now())


@receiver(post_save, sender=UnifiedGroupPracticeSession, dispatch_uid="independent_group_practice_daily_v1")
def group_practice_completed(sender, instance, raw=False, **kwargs):
    if raw or not instance.is_completed or not instance.completed_at:
        return
    code = instance.group.level.code.upper()
    if code == "A2":
        track, practice_id = TRACKS.VOCABULARY_A2, instance.group_id
    elif code == "A1":
        carriers = list(VocabularyGroup.objects.filter(level=instance.group.level)
                        .order_by("order", "id").values_list("pk", flat=True))
        if instance.group_id not in carriers:
            return
        practice_id = carriers.index(instance.group_id) + 1
        if practice_id > 9:
            return
        track = TRACKS.VOCABULARY_A1
    else:
        return
    record_completion(instance.user_id, track, group_practice_key(practice_id), instance.completed_at)


def daily_step_counts(track, plan, row):
    if not row:
        return 0, 0
    single = track == TRACKS.GRAMMAR or row.get("group_practice")
    total = 1 if single else 2
    if plan and plan.completed_at:
        return total, total
    if single:
        return int(bool(row["completed"])), total
    return int(bool(row.get("cards_done"))) + int(bool(row.get("practice_done"))), total


def _dashboard_rows(data, track):
    """Adapt one curriculum to the existing Gradivo desktop/mobile cards."""
    groups = data.get("grammar_blocks", data.get("vocabulary_groups", []))
    is_grammar = track == TRACKS.GRAMMAR
    rows = []
    track_rows(data)  # assign stable sequence positions to lessons and Practice
    for module_id, group in enumerate(groups, 1):
        items = group["rows"] + ([group["practice_row"]] if group.get("practice_row") else [])
        for row in items:
            group_practice = row.get("group_practice", False)
            url = row.get("url", "") if is_grammar else (
                row.get("practice_url", "") if group_practice or row.get("cards_done") else row.get("study_url", "")
            )
            rows.append({
                **row,
                "kind": "practice" if group_practice else ("grammar" if is_grammar else "vocabulary"),
                "track": track,
                "course_label": TRACKS(track).label,
                "module_id": module_id,
                "module_title": group["title"],
                "url": url if row["available"] and not row["locked"] else "",
            })
    return rows


def home(request, track):
    from grammar.a1_streak import current_streak
    today = timezone.localdate()
    data, plan, row = daily_state(request.user, track, today, create=True)
    dates = credited_dates(request.user, today)
    rows = _dashboard_rows(data, track)
    first_step = next((item for item in rows if row and item["key"] == row["key"]), None)
    plan_done = bool(plan and plan.completed_at)
    if first_step is not None and plan_done:
        # Preserve today's achievement even if the learner restarts the lesson.
        first_step["completed"] = True
    next_step = None
    if plan_done:
        # Today's minimum stays fixed at 100%. Extra lessons advance the
        # next unfinished course topic, without changing the calendar plan.
        next_step = next((item for item in rows if not item["completed"]), None)
        if next_step:
            next_step["is_next_extra"] = True
    if first_step:
        index = rows.index(next_step or first_step)
        # Follow the next lesson visually, without changing today's target.
        start = max(0, min(index - 2, len(rows) - 5))
        upcoming_steps = rows[start:start + 5]
        daily_done, day_total = daily_step_counts(track, plan, row)
        day_percent = round(100 * daily_done / day_total)
    else:
        upcoming_steps = rows[-5:]
        day_total = daily_done = 0
        day_percent = 100 if rows and all(item["completed"] for item in rows) else 0

    return render(request, "grammar/a1_portal_home.html", {
        "independent_course": True, "track": track, "track_title": TRACKS(track).label,
        "today": today, "total": data["total"], "done": data["done"], "row": row, "plan": plan,
        "plan_done": plan_done, "streak": current_streak(dates, today),
        "streak_today": today in dates, "nav_active": "home",
        # Separate the fixed calendar target from the lesson promoted in the hero.
        "first_step": first_step, "hero_step": next_step or first_step,
        "daily_steps": [first_step] if first_step else [],
        "upcoming_steps": upcoming_steps, "next_step": next_step,
        "learning_day": first_step["sequence_number"] if first_step else len(rows),
        "learning_days_total": len(rows),
        "day_total": day_total, "done_in_day": daily_done, "day_percent": day_percent,
        "day_arc_total": 157.08, "day_arc_remaining": round(157.08 * (100-day_percent)/100, 2),
        "day_is_complete": plan_done, "next_day_available": False,
        "course_complete": bool(rows and all(item["completed"] for item in rows)),
        "progress_percent": round(sum(bool(item["completed"]) for item in rows) / len(rows) * 100) if rows else 0,
    })


def profile(request):
    from grammar.a1_streak import current_streak
    today = timezone.localdate()
    dates = credited_dates(request.user, today)
    monday = today - timedelta(days=today.weekday())
    week_days = [{"label": label, "active": monday + timedelta(days=i) in dates,
                  "today": monday + timedelta(days=i) == today}
                 for i, label in enumerate(("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"))]
    tracks = []
    for track in (TRACKS.GRAMMAR, TRACKS.VOCABULARY_A1, TRACKS.VOCABULARY_A2):
        data = track_data(request.user, track)
        tracks.append({"title": TRACKS(track).label, "done": data.get("task_done", data["done"]),
                       "total": data.get("task_total", data["total"])})
    return render(request, "grammar/independent_profile.html", {
        "streak": current_streak(dates, today), "week_days": week_days,
        "tracks": tracks, "nav_active": "profile",
    })


def remaining_steps(user, track, today):
    if today in credited_dates(user, today):
        return []
    _, plan, row = daily_state(user, track, today)
    if plan and plan.completed_at:
        return []
    if row and row["available"] and not row["locked"] and not row["completed"]:
        return [f"{track}:{row['key']}"]
    return []
