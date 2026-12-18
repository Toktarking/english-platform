"""Opt-in independent courses. Reuses existing content and progress records."""
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from grammar.a1_course_view import curriculum
from grammar.course_access import (
    A1_FULL, a1_module_for_grammar_order, a1_module_requires_purchase,
    has_course_access,
)
from grammar.models import (GrammarLesson, GrammarLessonProgress,
    A1VocabularyPracticeProgress, IndependentCoursePreference)
from vocabulary.models import (
    LessonPracticeProgress, LessonStudyProgress, UnifiedGroupPracticeSession,
    UserWordProgress, VocabularyGroup, VocabularyLesson, VocabularyWord,
)

SESSION_GRAMMAR = "gradivo_independent_grammar_slug"

# Keep the 25 existing A1 positions and lesson IDs, then present the remaining
# original lessons in thematic order. Level labels are intentionally not
# changed: the old seed scripts store these lessons as A1.
FURTHER_BLOCKS = (
    ("Прошедшие времена", (24, 25, 26, 27, 28, 29)),
    ("Будущее", (37, 36, 38)),
    ("Жизненный опыт", (30, 31)),
    ("Расширяем грамматику", (9, 40, 42, 43, 44, 45, 56, 60)),
    ("Вопросы, условия и связи", (52, 53, 54, 46, 47, 55)),
    ("Продвинутые времена и конструкции", (32, 33, 34, 35, 39, 41, 48, 49, 50, 51)),
)
FURTHER_TITLES = {
    9: "Возвратные местоимения",
    24: "Past Simple — WAS / WERE",
    25: "Past Simple — правильные глаголы",
    26: "Past Simple — неправильные глаголы",
    27: "Past Simple — вопросы, отрицания и повторение",
    28: "Past Continuous",
    29: "Past Simple и Past Continuous",
    30: "Present Perfect",
    31: "Present Perfect и Past Simple",
    32: "Present Perfect Continuous",
    33: "Present Perfect и Present Perfect Continuous",
    34: "Past Perfect",
    35: "Past Perfect Continuous",
    36: "Future Simple — WILL",
    37: "BE GOING TO",
    38: "Present Continuous для будущего",
    39: "Future Continuous и Future Perfect",
    40: "Модальные глаголы",
    41: "Passive Voice",
    42: "Инфинитив и герундий",
    43: "Степени сравнения прилагательных",
    44: "Прилагательные и наречия",
    45: "Прилагательные на -ED и -ING",
    46: "Zero Conditional",
    47: "First Conditional",
    48: "Second Conditional",
    49: "Third Conditional",
    50: "Wish / If only",
    51: "Прямая и косвенная речь",
    52: "Типы вопросов",
    53: "Question Tags",
    54: "Относительные местоимения",
    55: "Словообразование",
    56: "As…as, too, enough, so, such",
    60: "Дроби, десятичные числа и проценты",
}


def _local_independent_courses():
    # Enable the new plans for ordinary local development, without changing
    # the production rollout or unlocking any paid lessons.
    return settings.DEBUG and connection.vendor == "sqlite"


def is_independent_pilot(user):
    if not user.is_authenticated or not user.is_active:
        return False
    if getattr(settings, "GRADIVO_INDEPENDENT_FOR_ALL", False):
        return True
    if _local_independent_courses():
        return True
    allowed = getattr(settings, "GRADIVO_INDEPENDENT_PILOT_USERS", "")
    names = {name.strip() for name in allowed.split(",") if name.strip()}
    return bool(user.is_staff or user.is_superuser or user.get_username() in names)


def _require_pilot(request):
    if not is_independent_pilot(request.user):
        raise Http404("Новый учебный план пока доступен только участникам тестирования")


def _can_open_order(user, order):
    module = a1_module_for_grammar_order(order)
    return (
        not getattr(settings, "GRADIVO_PAYWALL_ENABLED", False)
        or not a1_module_requires_purchase(module)
        or has_course_access(user, A1_FULL)
    )


def _ready_lessons():
    return GrammarLesson.objects.filter(
        level="A1", order__range=(1, 60), is_published=True,
    ).annotate(
        section_count=Count("sections", distinct=True),
        exercise_count=Count("exercises", filter=Q(exercises__is_published=True), distinct=True),
        final_count=Count(
            "exercises", filter=Q(exercises__is_published=True, exercises__section__isnull=True),
            distinct=True,
        ),
    )


def _is_ready(lesson):
    return bool(lesson and lesson.section_count and lesson.exercise_count and lesson.final_count)


def independent_grammar_selected(request, lesson):
    """Only the pilot-selected slug bypasses the legacy lesson-order redirect."""
    return (
        is_independent_pilot(request.user)
        and lesson.level == "A1"
        and 1 <= lesson.order <= 60
        and request.session.get(SESSION_GRAMMAR) == lesson.slug
        and _can_open_order(request.user, lesson.order)
    )


def _grammar_blocks():
    data = curriculum()
    basic_orders = [int(row["original_order"]) for row in data["grammar"]]
    blocks = [("Основы — программа A1", tuple(basic_orders))]
    blocks.extend(FURTHER_BLOCKS)
    orders = [order for _, items in blocks for order in items]
    if len(orders) != 60 or set(orders) != set(range(1, 61)):
        raise ValueError("Independent Grammar: invalid sequence of original lesson orders")
    return blocks


def independent_lesson_number(order):
    sequence = [item for _, orders in _grammar_blocks() for item in orders]
    return sequence.index(order) + 1


def _grammar_data(user):
    lessons = {lesson.order: lesson for lesson in _ready_lessons()}
    statuses = dict(GrammarLessonProgress.objects.filter(
        user=user, lesson_id__in=[lesson.id for lesson in lessons.values()],
    ).values_list("lesson_id", "status"))
    blocks, next_row, index, done, ready = [], None, 0, 0, 0
    # One purchase read, not one for each A1 card.
    full_access = (
        not getattr(settings, "GRADIVO_PAYWALL_ENABLED", False)
        or has_course_access(user, A1_FULL)
    )
    for title, orders in _grammar_blocks():
        rows = []
        for order in orders:
            index += 1
            lesson = lessons.get(order)
            available = _is_ready(lesson)
            completed = bool(lesson and statuses.get(lesson.id) == GrammarLessonProgress.Status.COMPLETED)
            locked = not full_access and a1_module_requires_purchase(a1_module_for_grammar_order(order))
            row = {
                "number": index, "key": order,
                "title": lesson.title if lesson else FURTHER_TITLES.get(order, "Грамматическая тема"),
                "completed": completed,
                "started": bool(lesson and statuses.get(lesson.id) == GrammarLessonProgress.Status.IN_PROGRESS),
                "available": available,
                "locked": locked,
                "url": reverse("independent_grammar_open", args=[order]) if available and not locked else "",
                "minutes": lesson.estimated_minutes if lesson else None,
            }
            done += int(completed)
            ready += int(available)
            if next_row is None and row["url"] and not completed:
                next_row = row
            rows.append(row)
        blocks.append({"title": title, "rows": rows, "done": sum(row["completed"] for row in rows),
                       "open": next_row in rows})
    return {"grammar_blocks": blocks, "total": index, "done": done, "ready": ready, "next_row": next_row}


def _vocabulary_data(user):
    # Do not import or reorganize words here. Use the existing A2 database
    # groups/lessons and their original primary keys to keep progress intact.
    groups = list(VocabularyGroup.objects.filter(
        level__code__iexact="A2", level__is_active=True,
    ).select_related("level").order_by("order", "id"))
    lessons = list(VocabularyLesson.objects.filter(
        group_id__in=[group.id for group in groups], is_active=True,
    ).annotate(word_count=Count("words", filter=Q(words__is_active=True))).filter(
        word_count__gt=0,
    ).order_by("group__order", "order", "id"))
    ids = [lesson.pk for lesson in lessons]
    finished_cards = set(LessonStudyProgress.objects.filter(
        user=user, lesson_id__in=ids, is_finished=True,
    ).values_list("lesson_id", flat=True))
    completed = set(LessonPracticeProgress.objects.filter(
        user=user, lesson_id__in=ids,
        stage1_completed=True, stage2_completed=True, stage3_completed=True, stage4_completed=True,
    ).values_list("lesson_id", flat=True))
    practiced_groups = set(UnifiedGroupPracticeSession.objects.filter(
        user=user, group_id__in=[group.pk for group in groups], is_completed=True,
    ).values_list("group_id", flat=True))
    rows_by_group = {}
    by_id = {group.pk: group for group in groups}
    next_row = None
    for lesson in lessons:
        group = by_id[lesson.group_id]
        study_url = reverse("vocabulary:lesson_detail", args=[group.level.code, lesson.pk])
        practice_url = reverse("vocabulary:lesson_practice", args=[group.level.code, lesson.pk])
        row = {
            "number": lesson.global_number or lesson.number, "key": lesson.pk,
            "available": True, "locked": False,
            "title": lesson.title or f"Урок {lesson.number}",
            "count": lesson.word_count, "practice_done": lesson.pk in completed,
            "completed": lesson.pk in completed and lesson.pk in finished_cards,
            "cards_done": lesson.pk in finished_cards, "study_url": study_url,
            "practice_url": practice_url,
        }
        if next_row is None and not row["completed"]:
            next_row = row
        rows_by_group.setdefault(group.pk, []).append(row)
    group_rows = []
    for group in groups:
        rows = rows_by_group.get(group.pk, [])
        if not rows:
            continue
        group_rows.append({
            "title": group.name, "rows": rows, "done": sum(row["completed"] for row in rows),
            "practice_id": group.pk,
            "practice_url": reverse("vocabulary:unified_group_practice", args=[group.level.code, group.pk]),
            "practice_done": group.pk in practiced_groups,
            "open": next_row in rows,
        })
    words = VocabularyWord.objects.filter(lesson_id__in=ids, is_active=True)
    studied = UserWordProgress.objects.filter(
        user=user, word__in=words, status__in=("learning", "review", "mastered"),
    ).count()
    return {
        "vocabulary_groups": group_rows,
        "total": len(lessons), "done": len(completed & finished_cards), "word_total": sum(item.word_count for item in lessons),
        "word_studied": studied, "next_row": next_row,
    }


def _vocabulary_a1_data(user):
    data = curriculum()
    source_ids = {sid for row in data["vocabulary"] for sid in row["source_ids"]}
    words = VocabularyWord.objects.filter(source_id__in=source_ids, lesson__group__level__code="A1", is_active=True)
    available_ids = set(words.values_list("source_id", flat=True))
    progress = {p.lesson_number: p for p in A1VocabularyPracticeProgress.objects.filter(user=user)}
    full_access = (not getattr(settings, "GRADIVO_PAYWALL_ENABLED", False)
                   or has_course_access(user, A1_FULL))
    carriers = list(VocabularyGroup.objects.filter(level__code="A1", level__is_active=True)
                    .order_by("order", "id").values_list("pk", flat=True))
    practiced = set(UnifiedGroupPracticeSession.objects.filter(user=user, group_id__in=carriers,
                    is_completed=True).values_list("group_id", flat=True))
    groups, next_row, done = [], None, 0
    for module in data["modules"]:
        rows = []
        for item in data["vocabulary"]:
            if item["module"] != module["id"]:
                continue
            number = item["number"]
            p = progress.get(number)
            passed = p.passed if p and isinstance(p.passed, dict) else {}
            practice_done = bool(p and p.completed_at and isinstance(passed.get("__classic__"), dict)
                             and passed["__classic__"].get("completed") is True)
            cards = passed.get("__classic_cards__", {})
            cards_done = isinstance(cards, dict) and cards.get("is_finished") is True
            completed = practice_done and cards_done
            available = set(item["source_ids"]).issubset(available_ids)
            locked = not full_access and a1_module_requires_purchase(module["id"])
            row = {"number": number, "key": number, "title": item["title"],
                   "count": len(item["source_ids"]), "completed": completed,
                   "cards_done": cards_done, "practice_done": practice_done,
                   "available": available, "locked": locked,
                   "study_url": reverse("a1_vocab_study", args=[number]) if available and not locked else "",
                   "practice_url": reverse("a1_vocab_practice", args=[number]) if available and not locked else ""}
            rows.append(row)
            done += int(completed)
            if next_row is None and not completed and available and not locked:
                next_row = row
        unlocked = bool(rows and all(row["available"] and not row["locked"] for row in rows)
                        and module["id"] <= len(carriers))
        groups.append({"title": module["title"], "rows": rows,
                       "practice_id": module["id"],
                       "done": sum(row["completed"] for row in rows), "open": next_row in rows,
                       "practice_url": reverse("a1_module_vocabulary_practice", args=[module["id"]]) if unlocked else "",
                       "practice_done": unlocked and carriers[module["id"] - 1] in practiced})
    return {"vocabulary_groups": groups, "total": len(data["vocabulary"]), "done": done,
            "word_total": len(source_ids), "word_studied": UserWordProgress.objects.filter(
                user=user, word__in=words, status__in=("learning", "review", "mastered")).count(),
            "next_row": next_row}


TRACKS = IndependentCoursePreference.Track
INDEPENDENT_TRACKS = (TRACKS.GRAMMAR, TRACKS.VOCABULARY_A1, TRACKS.VOCABULARY_A2)


def selected_track(user):
    if not is_independent_pilot(user):
        return None
    track = IndependentCoursePreference.objects.filter(user=user).values_list("track", flat=True).first()
    if getattr(settings, "GRADIVO_INDEPENDENT_FOR_ALL", False):
        # Old legacy or empty selection: route straight to new Grammar plan.
        return track if track in INDEPENDENT_TRACKS else TRACKS.GRAMMAR
    if track is None and _local_independent_courses():
        return TRACKS.GRAMMAR
    return track if track in INDEPENDENT_TRACKS else None


def track_data(user, track):
    if track == TRACKS.GRAMMAR:
        return _grammar_data(user)
    if track == TRACKS.VOCABULARY_A1:
        return _with_group_practices(_vocabulary_a1_data(user))
    if track == TRACKS.VOCABULARY_A2:
        return _with_group_practices(_vocabulary_data(user))
    raise ValueError("Unknown independent course")


# Reserve a positive key namespace for group Practice without changing existing
# lesson IDs or the IndependentDailyPlan schema (32-bit positive integer safe).
GROUP_PRACTICE_KEY_BASE = 1 << 30


def group_practice_key(practice_id):
    practice_id = int(practice_id)
    if not 0 < practice_id < GROUP_PRACTICE_KEY_BASE:
        raise ValueError("Invalid group Practice identifier")
    return GROUP_PRACTICE_KEY_BASE + practice_id


def _with_group_practices(data):
    for number, group in enumerate(data["vocabulary_groups"], 1):
        lessons = group["rows"]
        if not lessons:
            continue
        if any(row["key"] >= GROUP_PRACTICE_KEY_BASE for row in lessons):
            raise ValueError("Vocabulary lesson key overlaps group Practice namespace")
        group["practice_row"] = {
            "key": group_practice_key(group["practice_id"]),
            "number": number,
            "title": "Закрепление группы",
            "group_practice": True,
            "completed": bool(group["practice_done"]),
            "available": bool(group["practice_url"]),
            "locked": any(row["locked"] for row in lessons),
            "practice_url": group["practice_url"],
        }
    rows = track_rows(data)
    data["next_row"] = next((row for row in rows if not row["completed"]), None)
    data["task_total"] = len(rows)
    data["task_done"] = sum(bool(row["completed"]) for row in rows)
    data["practice_total"] = sum(bool(row.get("group_practice")) for row in rows)
    data["practice_done"] = sum(bool(row.get("group_practice") and row["completed"]) for row in rows)
    for group in data["vocabulary_groups"]:
        group["open"] = data["next_row"] in group["rows"] or (
            data["next_row"] is not None and data["next_row"] == group.get("practice_row"))
    return data


def track_rows(data):
    rows = []
    for group in data.get("grammar_blocks", data.get("vocabulary_groups", [])):
        rows.extend(group["rows"])
        if group.get("practice_row"):
            rows.append(group["practice_row"])
    for sequence, row in enumerate(rows, 1):
        row["sequence_number"] = sequence
    return rows


def lesson_blocked_by_group_practice(user, track, key):
    """Completed lessons can be repeated; a new group requires previous Practice."""
    if not is_independent_pilot(user):
        return False
    pending = False
    for row in track_rows(track_data(user, track)):
        if row["key"] == key and not row.get("group_practice"):
            return pending and not row["completed"]
        if row.get("group_practice") and not row["completed"]:
            pending = True
    return False


def group_practice_blocked(user, track, practice_id):
    if not is_independent_pilot(user):
        return False
    key = group_practice_key(practice_id)
    pending = False
    for row in track_rows(track_data(user, track)):
        if row["key"] == key:
            return not row["completed"] and (pending or row["locked"] or not row["available"])
        pending |= not row["completed"]
    return True


@login_required
@require_POST
def independent_course_select(request):
    _require_pilot(request)
    track = request.POST.get("track")
    if track not in (*INDEPENDENT_TRACKS, TRACKS.LEGACY):
        raise Http404("Неизвестный курс")
    if track == TRACKS.LEGACY and getattr(settings, "GRADIVO_INDEPENDENT_FOR_ALL", False):
        # Preserve existing purchase flow, without switching dashboards.
        return redirect("a1_paywall")
    IndependentCoursePreference.objects.update_or_create(user=request.user, defaults={"track": track})
    if track in INDEPENDENT_TRACKS and request.POST.get("return_to") == "plan":
        # The learner may start from the course map without visiting Home.
        # Pin today's lesson before allowing completion from that map.
        from grammar.independent_daily import daily_state
        daily_state(request.user, track, create=True)
        return redirect("independent_courses")
    return redirect("a1_app_home")


@login_required
def independent_courses(request):
    _require_pilot(request)
    active = selected_track(request.user)
    tab = request.GET.get("tab", active or TRACKS.GRAMMAR)
    tab = TRACKS.VOCABULARY_A2 if tab == "vocabulary" else tab
    if tab not in INDEPENDENT_TRACKS:
        tab = TRACKS.GRAMMAR
    data = track_data(request.user, tab)
    return render(request, "grammar/independent_courses.html", {
        **data, "tab": tab, "selected_track": active, "track_title": TRACKS(tab).label,
        "independent_all_users": getattr(settings, "GRADIVO_INDEPENDENT_FOR_ALL", False),
        "nav_active": "study",
        "progress_percent": round(data.get("task_done", data["done"]) /
                                  data.get("task_total", data["total"]) * 100) if data["total"] else 0,
    })


@login_required
def independent_grammar_open(request, original_order):
    _require_pilot(request)
    if not _can_open_order(request.user, original_order):
        return redirect("a1_paywall")
    lesson = get_object_or_404(_ready_lessons(), order=original_order)
    if not _is_ready(lesson):
        raise Http404("Урок ещё не готов")
    request.session[SESSION_GRAMMAR] = lesson.slug
    return redirect("grammar:lesson", slug=lesson.slug)
