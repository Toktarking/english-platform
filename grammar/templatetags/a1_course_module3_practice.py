from django import template
from django.urls import reverse

from vocabulary.models import (
    UnifiedGroupPracticeSession,
    VocabularyGroup,
    VocabularyLevel,
)


register = template.Library()


@register.simple_tag
def a1_module3_practice(
    user,
    module_id,
    ordinary_completed,
    ordinary_total,
):

    try:
        module_id = int(
            module_id
        )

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


    # Только Module 3.
    if module_id != 3:

        return {
            "enabled": False,
        }


    result = {
        "enabled":
            True,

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


    # Module 3 = третий carrier group.
    if len(groups) < 3:
        return result


    group = groups[2]


    result["completed"] = (
        UnifiedGroupPracticeSession.objects
        .filter(
            user=user,
            group=group,
            is_completed=True,
        )
        .exists()
    )


    if result["unlocked"]:

        result["url"] = reverse(
            "a1_module_vocabulary_practice",
            kwargs={
                "module_number":
                    3,
            },
        )


    return result
