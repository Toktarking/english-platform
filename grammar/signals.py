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
