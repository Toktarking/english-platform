# TEMP_QA_COMPLETE_BUTTON_V1
# Временные инструменты тестирования.
# Доступны ТОЛЬКО пользователю toktar343.

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from grammar.course_plan import update_grammar_daily_progress
from grammar.models import (
    A1VocabularyPracticeProgress,
    GrammarLesson,
    GrammarLessonProgress,
    GrammarTopicAssessment,
)

from vocabulary.models import (
    UnifiedGroupPracticeSession,
    VocabularyGroup,
)

from vocabulary.unified_practice import (
    finish_unified_practice,
    get_or_create_unified_practice,
)


QA_USERNAMES = {"toktar343", "toktarqa"}


def _qa_only(request):
    if request.user.username not in QA_USERNAMES:
        raise Http404()


# ============================================================
# GRAMMAR
# ============================================================

@login_required
@require_POST
@transaction.atomic
def complete_grammar(request, slug):

    _qa_only(request)

    lesson = get_object_or_404(
        GrammarLesson,
        slug=slug,
        is_published=True,
    )

    progress, _ = (
        GrammarLessonProgress.objects
        .select_for_update()
        .get_or_create(
            user=request.user,
            lesson=lesson,
        )
    )

    now = timezone.now()

    total = (
        lesson.exercises
        .filter(is_published=True)
        .count()
    )

    progress.status = (
        GrammarLessonProgress
        .Status
        .COMPLETED
    )

    progress.score = 100
    progress.correct_answers = total
    progress.total_questions = total

    progress.xp_earned = (
        lesson.xp_reward
    )

    if progress.started_at is None:
        progress.started_at = now

    progress.completed_at = (
        progress.completed_at
        or now
    )

    progress.save(
        update_fields=[
            "status",
            "score",
            "correct_answers",
            "total_questions",
            "xp_earned",
            "started_at",
            "completed_at",
            "updated_at",
        ]
    )

    GrammarTopicAssessment.objects.update_or_create(
        user=request.user,
        lesson=lesson,
        defaults={
            "status":
                GrammarTopicAssessment
                .Status
                .MASTERED,

            "source":
                GrammarTopicAssessment
                .Source
                .LESSON,

            "correct_answers":
                total,

            "total_questions":
                total,
        },
    )

    update_grammar_daily_progress(
        request.user
    )

    return redirect(
        "a1_app_home"
    )


# ============================================================
# VOCABULARY A1
# ============================================================

@login_required
@require_POST
@transaction.atomic
def complete_vocabulary(request, number):

    _qa_only(request)

    if not 1 <= number <= 100:
        raise Http404()

    record, _ = (
        A1VocabularyPracticeProgress.objects
        .select_for_update()
        .get_or_create(
            user=request.user,
            lesson_number=number,
            defaults={
                "passed": {},
            },
        )
    )

    raw = (
        record.passed
        if isinstance(record.passed, dict)
        else {}
    )

    classic = raw.get(
        "__classic__",
        {},
    )

    if not isinstance(classic, dict):
        classic = {}

    classic.update({
        "current_stage":
            "completed",

        "practice_state":
            {},

        "stage1_completed":
            True,

        "stage2_completed":
            True,

        "stage3_completed":
            True,

        "stage4_completed":
            True,

        "stage1_mistakes":
            0,

        "stage2_mistakes":
            0,

        "stage3_mistakes":
            0,

        "stage4_mistakes":
            0,

        "stage1_seconds":
            0,

        "stage2_seconds":
            0,

        "stage3_seconds":
            0,

        "stage4_seconds":
            0,

        "completed":
            True,
    })

    raw["__classic__"] = classic

    # Карточки тоже считаем просмотренными,
    # чтобы при повторном открытии урок был целиком завершён.
    cards = raw.get(
        "__classic_cards__",
        {},
    )

    if not isinstance(cards, dict):
        cards = {}

    cards["is_finished"] = True

    raw["__classic_cards__"] = cards

    record.passed = raw

    record.completed_at = (
        record.completed_at
        or timezone.now()
    )

    record.save(
        update_fields=[
            "passed",
            "completed_at",
            "updated_at",
        ]
    )

    return redirect(
        "a1_app_home"
    )


# ============================================================
# UNIFIED PRACTICE
# ============================================================

@login_required
@require_POST
@transaction.atomic
def complete_practice(request, group_id):

    _qa_only(request)

    group = get_object_or_404(
        VocabularyGroup,
        id=group_id,
    )

    session = (
        get_or_create_unified_practice(
            user=request.user,
            group=group,
        )
    )

    session = (
        UnifiedGroupPracticeSession.objects
        .select_for_update()
        .get(
            pk=session.pk,
        )
    )

    if not session.is_completed:
        finish_unified_practice(
            session
        )

    return redirect(
        "a1_app_home"
    )


# TEMP_QA_COMPLETE_VOCABULARY_A2_V1
@login_required
@require_POST
@transaction.atomic
def complete_vocabulary_a2(request, lesson_id):
    """Test shortcut: complete both cards and practice for this QA user only."""
    _qa_only(request)
    if not request.user.is_active:
        raise Http404()

    from vocabulary.models import (
        VocabularyLesson, LessonStudyProgress, LessonPracticeProgress,
    )

    lesson = get_object_or_404(
        VocabularyLesson.objects.select_related("group__level"),
        pk=lesson_id, is_active=True,
        group__level__code__iexact="A2", group__level__is_active=True,
    )
    count = lesson.words.filter(is_active=True).count()
    if not count:
        raise Http404()

    now = timezone.now()
    study, _ = LessonStudyProgress.objects.select_for_update().get_or_create(
        user=request.user, lesson=lesson,
    )
    study.current_index = count - 1
    study.max_seen_index = max(study.max_seen_index, count - 1)
    study.is_finished = True
    study.finished_at = study.finished_at or now
    study.save()

    practice, _ = LessonPracticeProgress.objects.select_for_update().get_or_create(
        user=request.user, lesson=lesson,
    )
    practice.current_stage = LessonPracticeProgress.Stage.COMPLETED
    practice.practice_state = {}
    for i in range(1, 5):
        setattr(practice, f"stage{i}_completed", True)
    practice.first_opened_at = practice.first_opened_at or now
    practice.last_opened_at = now
    practice.completed_at = practice.completed_at or now
    # Save normally: existing post_save handlers credit the assigned daily plan.
    practice.save()
    return redirect("a1_app_home")
