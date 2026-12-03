from django import template
from django.urls import reverse

from vocabulary.models import (
    UnifiedGroupPracticeSession,
    VocabularyGroup,
    VocabularyLevel,
)


register = template.Library()


@register.simple_tag
def a1_module2_practice(
    user,
    module_id,
    ordinary_completed,
    ordinary_total,
):

    try:
        module_id = int(module_id)
        ordinary_completed = int(
            ordinary_completed
        )
        ordinary_total = int(
            ordinary_total
        )

    except (
        TypeError,
        ValueError,
    ):
        return {
            "enabled": False,
        }


    if module_id != 2:

        return {
            "enabled": False,
        }


    result = {
        "enabled": True,

        "completed":
            False,

        "unlocked":
            (
                ordinary_total > 0
                and
                ordinary_completed
                >=
                ordinary_total
            ),

        "url":
            "",

        # 14 ordinary + Practice 2
        "total_steps":
            ordinary_total + 1,

        "steps_completed":
            ordinary_completed,

        "progress_percent":
            0,
    }


    if (
        not user
        or
        not user.is_authenticated
    ):
        return result


    level = (
        VocabularyLevel.objects
        .filter(
            code__iexact="A1",
            is_active=True,
        )
        .first()
    )


    if level is None:
        return result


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


    if len(groups) < 2:
        return result


    # Module 2 = второй carrier group.
    group = groups[1]


    completed = (
        UnifiedGroupPracticeSession.objects
        .filter(
            user=user,
            group=group,
            is_completed=True,
        )
        .exists()
    )


    result["completed"] = completed


    if completed:

        result[
            "steps_completed"
        ] += 1


    result[
        "progress_percent"
    ] = round(
        result[
            "steps_completed"
        ]
        /
        result[
            "total_steps"
        ]
        *
        100
    )


    if result["unlocked"]:

        result["url"] = reverse(
            "a1_module_vocabulary_practice",
            kwargs={
                "module_number": 2,
            },
        )


    return result
