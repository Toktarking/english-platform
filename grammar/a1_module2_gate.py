from django.urls import reverse

from grammar.models import (
    A1VocabularyPracticeProgress,
    GrammarLesson,
    GrammarLessonProgress,
)

from grammar.a1_vocab_classic import (
    _classic,
)

from vocabulary.models import (
    UnifiedGroupPracticeSession,
    VocabularyGroup,
    VocabularyLevel,
)


MODULE2_VOCABULARY_NUMBERS = tuple(
    range(13, 25)
)


def _module2_grammar_lessons():

    # Новый учебный план:
    #
    # Grammar 6 -> possessive-case
    # Grammar 7 -> have-has-have-got
    #
    # personal-object-possessive-pronouns
    # уже используется в Module 1 как новый Grammar 1.

    slugs = (
        "possessive-case",
        "have-has-have-got",
    )

    lessons = list(
        GrammarLesson.objects
        .filter(
            level="A1",
            slug__in=slugs,
        )
        .order_by("order")
    )

    if len(lessons) != 2:
        return []

    return lessons


def get_module2_practice_gate(
    user,
):

    result = {
        "ordinary_complete": False,

        "practice_pending": False,

        "practice_completed": False,

        "practice_url": "",

        "grammar_completed": 0,

        "grammar_total": 2,

        "vocabulary_completed": 0,

        "vocabulary_total": 12,

        "ordinary_completed": 0,

        "ordinary_total": 14,
    }


    if (
        not user
        or
        not user.is_authenticated
    ):
        return result


    # ========================================================
    # GRAMMAR 6–7
    # ========================================================

    grammar_lessons = (
        _module2_grammar_lessons()
    )

    grammar_ids = [
        lesson.id
        for lesson
        in grammar_lessons
    ]


    grammar_completed = (
        GrammarLessonProgress.objects
        .filter(
            user=user,
            lesson_id__in=grammar_ids,
            status=(
                GrammarLessonProgress
                .Status
                .COMPLETED
            ),
        )
        .count()
    )


    grammar_ready = (
        len(grammar_lessons) == 2
        and
        grammar_completed == 2
    )


    # ========================================================
    # VOCABULARY 13–24
    # ========================================================

    records = {
        record.lesson_number:
            record

        for record in (
            A1VocabularyPracticeProgress.objects
            .filter(
                user=user,
                lesson_number__in=(
                    MODULE2_VOCABULARY_NUMBERS
                ),
            )
        )
    }


    vocabulary_completed = 0


    for number in (
        MODULE2_VOCABULARY_NUMBERS
    ):

        record = records.get(
            number
        )

        if record is None:
            continue


        raw = (
            record.passed
            if isinstance(
                record.passed,
                dict,
            )
            else {}
        )


        progress = _classic(
            raw
        )


        if progress.get(
            "completed",
            False,
        ):
            vocabulary_completed += 1


    vocabulary_ready = (
        vocabulary_completed
        ==
        len(
            MODULE2_VOCABULARY_NUMBERS
        )
    )


    ordinary_complete = (
        grammar_ready
        and
        vocabulary_ready
    )


    # ========================================================
    # PRACTICE 2
    # ========================================================

    level = (
        VocabularyLevel.objects
        .filter(
            code__iexact="A1",
            is_active=True,
        )
        .first()
    )


    group = None


    if level is not None:

        groups = list(
            VocabularyGroup.objects
            .filter(
                level=level,
            )
            .order_by(
                "order",
                "id",
            )
        )

        if len(groups) >= 2:
            group = groups[1]


    practice_completed = False


    if group is not None:

        practice_completed = (
            UnifiedGroupPracticeSession.objects
            .filter(
                user=user,
                group=group,
                is_completed=True,
            )
            .exists()
        )


    practice_url = reverse(
        "a1_module_vocabulary_practice",
        kwargs={
            "module_number": 2,
        },
    )


    result.update(
        {
            "grammar_completed":
                grammar_completed,

            "vocabulary_completed":
                vocabulary_completed,

            "ordinary_completed":
                (
                    grammar_completed
                    +
                    vocabulary_completed
                ),

            "ordinary_complete":
                ordinary_complete,

            "practice_pending":
                (
                    ordinary_complete
                    and
                    not practice_completed
                ),

            "practice_completed":
                practice_completed,

            "practice_url":
                practice_url,
        }
    )


    return result
