from django import template

from vocabulary.models import (
    VocabularyGroup,
    VocabularyLevel,
)

from vocabulary.unified_practice import (
    get_unified_available_stage_count,
)


register = template.Library()


@register.simple_tag
def a1_reward_stage_count(user):
    """
    1 = Multiple Choice
    2 = + Spelling
    3 = + Context
    4 = + Listening
    """

    if (
        not user
        or
        not user.is_authenticated
    ):
        return 1

    level = (
        VocabularyLevel.objects
        .filter(
            code__iexact="A1",
            is_active=True,
        )
        .first()
    )

    if level is None:
        return 1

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

    if group is None:
        return 1

    return get_unified_available_stage_count(
        user,
        group,
    )


# ============================================================
# A1 AVAILABLE PRACTICE STAGES
# ============================================================

from vocabulary.models import (
    VocabularyGroup,
    VocabularyLevel,
)

from vocabulary.unified_practice import (
    get_unified_available_stage_count,
)


@register.simple_tag
def a1_available_stage_count(user):
    """
    Количество доступных режимов A1:

    1 = Choice
    2 = + Spelling
    3 = + Context
    4 = + Listening
    """

    if (
        not user
        or
        not user.is_authenticated
    ):
        return 1


    level = (
        VocabularyLevel.objects
        .filter(
            code__iexact="A1",
            is_active=True,
        )
        .first()
    )


    if level is None:
        return 1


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


    if group is None:
        return 1


    return (
        get_unified_available_stage_count(
            user,
            group,
        )
    )

