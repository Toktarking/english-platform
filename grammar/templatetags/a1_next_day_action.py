from django import template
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


register = template.Library()


MODULE_VOCABULARY = {
    1: tuple(range(1, 13)),
    2: tuple(range(13, 25)),
    3: tuple(range(25, 35)),
    4: tuple(range(35, 47)),
    5: tuple(range(47, 65)),
    6: tuple(range(65, 73)),
    7: tuple(range(73, 82)),
    8: tuple(range(82, 91)),
    9: tuple(range(91, 101)),
}


MODULE_GRAMMAR_ORDERS = {
    1: (7, 10, 1, 8, 2, 3),
    2: (57, 16),
    3: (58, 59),
    4: (15, 17),
    5: (11, 12, 13, 14),
    6: (18,),
    7: (20, 19),
    8: (4, 6, 5),
    9: (21, 22, 23),
}


def _vocabulary_completed(
    user,
    lesson_number,
):

    progress = (
        A1VocabularyPracticeProgress.objects
        .filter(
            user=user,
            lesson_number=lesson_number,
        )
        .first()
    )

    if progress is None:
        return False


    passed = (
        progress.passed
        if isinstance(
            progress.passed,
            dict,
        )
        else {}
    )


    classic = (
        passed.get(
            "__classic__",
            {},
        )
    )


    return bool(
        progress.completed_at
        or
        classic.get(
            "completed"
        )
    )


def _grammar_completed(
    user,
    original_order,
):

    lesson = (
        GrammarLesson.objects
        .filter(
            level="A1",
            order=original_order,
        )
        .first()
    )

    if lesson is None:
        return False


    return (
        GrammarLessonProgress.objects
        .filter(
            user=user,
            lesson=lesson,
            status=(
                GrammarLessonProgress
                .Status
                .COMPLETED
            ),
        )
        .exists()
    )


def _module_regular_completed(
    user,
    module_number,
):

    vocabulary_numbers = (
        MODULE_VOCABULARY.get(
            module_number,
            (),
        )
    )

    if not vocabulary_numbers:
        return False


    for number in vocabulary_numbers:

        if not _vocabulary_completed(
            user,
            number,
        ):
            return False


    grammar_orders = (
        MODULE_GRAMMAR_ORDERS.get(
            module_number,
            (),
        )
    )


    for original_order in grammar_orders:

        if not _grammar_completed(
            user,
            original_order,
        ):
            return False


    return True


def _module_practice_completed(
    user,
    module_number,
):

    level = (
        VocabularyLevel.objects
        .filter(
            code__iexact="A1",
            is_active=True,
        )
        .first()
    )

    if level is None:
        return False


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


    index = (
        module_number - 1
    )

    if (
        index < 0
        or
        index >= len(groups)
    ):
        return False


    carrier_group = (
        groups[index]
    )


    return (
        UnifiedGroupPracticeSession.objects
        .filter(
            user=user,
            group=carrier_group,
            is_completed=True,
        )
        .exists()
    )


def _last_module(
    daily_steps,
):

    steps = list(
        daily_steps
        or []
    )

    for step in reversed(
        steps
    ):

        if not isinstance(
            step,
            dict,
        ):
            continue


        value = (
            step.get(
                "module_id"
            )
        )


        try:
            value = int(
                value
            )

        except (
            TypeError,
            ValueError,
        ):
            continue


        if value in MODULE_VOCABULARY:
            return value


    return None


@register.simple_tag
def a1_next_day_action(
    user,
    daily_steps,
    next_day_available=True,
):

    result = {
        "show":
            False,

        "kind":
            "",

        "url":
            "",

        "label":
            "",

        "title":
            "",

        "subtitle":
            "",
    }


    if (
        not user
        or
        not user.is_authenticated
    ):
        return result


    module_number = (
        _last_module(
            daily_steps
        )
    )


    # ========================================================
    # MODULE FINISHED
    # → PRACTICE MUST COME BEFORE NEXT MODULE
    # ========================================================

    if (
        module_number
        and
        _module_regular_completed(
            user,
            module_number,
        )
        and
        not _module_practice_completed(
            user,
            module_number,
        )
    ):

        try:

            practice_url = reverse(
                "a1_module_vocabulary_practice",
                kwargs={
                    "module_number":
                        module_number,
                },
            )

        except Exception:

            practice_url = ""


        if practice_url:

            return {
                "show":
                    True,

                "kind":
                    "practice",

                "url":
                    practice_url,

                "label":
                    (
                        "Перейти к "
                        "Vocabulary Practice →"
                    ),

                "title":
                    (
                        "Модуль "
                        f"{module_number} завершён"
                    ),

                "subtitle":
                    (
                        "Перед следующим модулем "
                        "нужно пройти итоговую "
                        "Vocabulary Practice."
                    ),
            }


    # ========================================================
    # NORMAL NEXT DAY
    # ========================================================

    if next_day_available:

        return {
            "show":
                True,

            "kind":
                "next_day",

            "url":
                (
                    reverse(
                        "a1_app_home"
                    )
                    +
                    "?next_day=1"
                ),

            "label":
                "Перейти к следующему дню →",

            "title":
                "Все задания этого дня выполнены!",

            "subtitle":
                (
                    "Можно продолжить обучение "
                    "по следующему дневному плану."
                ),
        }


    return result
