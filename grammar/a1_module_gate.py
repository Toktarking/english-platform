from django.urls import reverse

from grammar.models import (
    A1VocabularyPracticeProgress,
    GrammarLesson,
    GrammarLessonProgress,
)

from vocabulary.models import (
    UnifiedGroupPracticeSession,
    VocabularyGroup,
    VocabularyLevel,
)

from grammar.a1_vocab_classic import (
    LEGACY_KEY,
    _classic,
)


MODULE1_GRAMMAR_SLUGS = (
    "personal-object-possessive-pronouns",
    "to-be-am-is-are",
    "articles-a-an",
    "this-that-these-those",
    "definite-article-the",
    "zero-article",
)

MODULE1_VOCABULARY_NUMBERS = tuple(
    range(1, 13)
)


def get_module1_practice_gate(user):

    result = {
        "ordinary_complete": False,
        "practice_pending": False,
        "practice_completed": False,
        "practice_url": "",
        "grammar_completed": 0,
        "grammar_total": 6,
        "vocabulary_completed": 0,
        "vocabulary_total": 12,
    }


    if (
        not user
        or
        not user.is_authenticated
    ):
        return result


    # ========================================================
    # GRAMMAR 1–6
    # ========================================================

    grammar_lessons = list(
        GrammarLesson.objects
        .filter(
            level="A1",
            slug__in=MODULE1_GRAMMAR_SLUGS,
        )
    )


    grammar_ids = [
        lesson.id
        for lesson in grammar_lessons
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
        len(grammar_lessons)
        ==
        len(MODULE1_GRAMMAR_SLUGS)
        and
        grammar_completed
        ==
        len(MODULE1_GRAMMAR_SLUGS)
    )


    # ========================================================
    # VOCABULARY 1–12
    # ========================================================

    records = {
        record.lesson_number: record

        for record in (
            A1VocabularyPracticeProgress.objects
            .filter(
                user=user,
                lesson_number__in=(
                    MODULE1_VOCABULARY_NUMBERS
                ),
            )
        )
    }


    vocabulary_completed = 0


    for number in MODULE1_VOCABULARY_NUMBERS:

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
        len(MODULE1_VOCABULARY_NUMBERS)
    )


    ordinary_complete = (
        grammar_ready
        and
        vocabulary_ready
    )


    # ========================================================
    # VOCABULARY PRACTICE MODULE 1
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

        group = (
            VocabularyGroup.objects
            .filter(
                level=level,
            )
            .order_by(
                "order",
                "id",
            )
            .first()
        )


    practice_completed = False
    practice_url = ""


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


        practice_url = (
            reverse(
                "vocabulary:unified_group_practice",
                kwargs={
                    "level_code":
                        level.code,

                    "group_id":
                        group.id,
                },
            )
            +
            "?a1_module=1"
        )


    result.update(
        {
            "ordinary_complete":
                ordinary_complete,

            "practice_pending":
                (
                    ordinary_complete
                    and
                    not practice_completed
                    and
                    bool(practice_url)
                ),

            "practice_completed":
                practice_completed,

            "practice_url":
                practice_url,

            "grammar_completed":
                grammar_completed,

            "vocabulary_completed":
                vocabulary_completed,
        }
    )


    return result
