from django.db.models.signals import post_save
from django.dispatch import receiver

from grammar.a1_course_view import curriculum
from grammar.bonus import (
    GRAMMAR_BONUS,
    PRACTICE_BONUS,
    VOCABULARY_BONUS,
    award_bonus,
)
from grammar.models import (
    A1VocabularyPracticeProgress,
    GrammarLessonProgress,
)

from vocabulary.models import (
    UnifiedGroupPracticeSession,
)


def _grammar_number(progress):
    if (
        progress.lesson.level
        !=
        "A1"
    ):
        return None

    by_original = {
        int(item["original_order"]):
            int(item["number"])
        for item in curriculum()["grammar"]
    }

    return by_original.get(
        int(progress.lesson.order)
    )


def _classic_completed(progress):
    raw = (
        progress.passed
        if isinstance(
            progress.passed,
            dict,
        )
        else {}
    )

    classic = raw.get(
        "__classic__",
        {},
    )

    return (
        isinstance(
            classic,
            dict,
        )
        and
        classic.get("completed")
        is True
    )


@receiver(
    post_save,
    sender=GrammarLessonProgress,
)
def award_a1_grammar_bonus(
    sender,
    instance,
    **kwargs,
):

    if (
        instance.status
        !=
        GrammarLessonProgress
        .Status
        .COMPLETED
    ):
        return

    number = _grammar_number(
        instance
    )

    if number is None:
        return

    award_bonus(
        user=instance.user,
        amount=GRAMMAR_BONUS,
        source_type="grammar",
        source_key=(
            f"a1:grammar:{number}"
        ),
        description=(
            f"Grammar {number} · "
            f"{instance.lesson.title}"
        ),
    )


@receiver(
    post_save,
    sender=A1VocabularyPracticeProgress,
)
def award_a1_vocabulary_bonus(
    sender,
    instance,
    **kwargs,
):

    if not instance.completed_at:
        return

    if not (
        1
        <=
        int(instance.lesson_number)
        <=
        100
    ):
        return

    if not _classic_completed(
        instance
    ):
        return

    number = int(
        instance.lesson_number
    )

    award_bonus(
        user=instance.user,
        amount=VOCABULARY_BONUS,
        source_type="vocabulary",
        source_key=(
            f"a1:vocabulary:{number}"
        ),
        description=(
            f"Vocabulary {number}"
        ),
    )


@receiver(
    post_save,
    sender=UnifiedGroupPracticeSession,
)
def award_a1_practice_bonus(
    sender,
    instance,
    **kwargs,
):

    if not instance.is_completed:
        return

    group = instance.group

    if (
        group.level.code.upper()
        !=
        "A1"
    ):
        return

    number = int(
        group.order
    )

    if not (
        1 <= number <= 9
    ):
        return

    award_bonus(
        user=instance.user,
        amount=PRACTICE_BONUS,
        source_type="practice",
        source_key=(
            f"a1:practice:{number}"
        ),
        description=(
            f"Practice {number}"
        ),
    )

# GRADIVO_A2_LESSON_BONUS_V1
# Award only when an A2 lesson becomes fully completed (cards and practice).
# The stable lesson PK and existing award_bonus transaction prevent duplicates.
from django.db.models.signals import pre_save
from vocabulary.models import LessonStudyProgress, LessonPracticeProgress


def _a2_bonus_ready(user_id, lesson_id):
    return (
        LessonStudyProgress.objects.filter(
            user_id=user_id, lesson_id=lesson_id, is_finished=True,
        ).exists()
        and LessonPracticeProgress.objects.filter(
            user_id=user_id, lesson_id=lesson_id,
            completed_at__isnull=False, stage1_completed=True,
            stage2_completed=True, stage3_completed=True, stage4_completed=True,
        ).exists()
    )


@receiver(pre_save, sender=LessonStudyProgress, dispatch_uid="a2_bonus_before_cards")
@receiver(pre_save, sender=LessonPracticeProgress, dispatch_uid="a2_bonus_before_practice")
def _a2_bonus_before_save(sender, instance, raw=False, **kwargs):
    instance._gradivo_a2_was_complete = True
    if raw or instance.lesson.group.level.code.upper() != "A2":
        return
    # Do not treat an ordinary save of an old completed lesson as new credit.
    instance._gradivo_a2_was_complete = _a2_bonus_ready(instance.user_id, instance.lesson_id)


@receiver(post_save, sender=LessonStudyProgress, dispatch_uid="a2_bonus_after_cards")
@receiver(post_save, sender=LessonPracticeProgress, dispatch_uid="a2_bonus_after_practice")
def _award_a2_lesson_bonus(sender, instance, raw=False, **kwargs):
    if raw or getattr(instance, "_gradivo_a2_was_complete", True):
        return
    if instance.lesson.group.level.code.upper() != "A2":
        return
    if not _a2_bonus_ready(instance.user_id, instance.lesson_id):
        return
    lesson = instance.lesson
    number = lesson.global_number or lesson.number
    award_bonus(
        user=instance.user,
        amount=VOCABULARY_BONUS,
        source_type="vocabulary",
        source_key=f"a2:vocabulary:{lesson.pk}",
        description=f"Vocabulary A2 · Урок {number}",
    )

@receiver(post_save, sender=UnifiedGroupPracticeSession,
          dispatch_uid="a2_group_practice_bonus_v1")
def award_a2_group_practice_bonus(sender, instance, raw=False, **kwargs):
    if raw or not instance.is_completed:
        return
    if instance.group.level.code.upper() != "A2":
        return
    from grammar.bonus import sync_a2_practice_bonuses
    sync_a2_practice_bonuses(instance.user)
