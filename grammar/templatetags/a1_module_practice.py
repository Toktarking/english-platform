from django import template
from django.urls import reverse

from vocabulary.models import (
    UnifiedGroupPracticeSession,
    VocabularyGroup,
    VocabularyLevel,
)


register = template.Library()


def _value(
    obj,
    name,
    default=0,
):

    if isinstance(obj, dict):
        return obj.get(
            name,
            default,
        ) or default

    return getattr(
        obj,
        name,
        default,
    ) or default


@register.simple_tag
def a1_module1_practice(
    user,
):
    """
    Module 1 Vocabulary Practice.

    Используем существующий Unified Practice.
    Механика Practice не меняется.
    """

    result = {
        "available": False,
        "completed": False,
        "started": False,
        "url": "",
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
        return result


    session = (
        UnifiedGroupPracticeSession.objects
        .filter(
            user=user,
            group=group,
        )
        .first()
    )


    url = reverse(
        "vocabulary:unified_group_practice",
        kwargs={
            "level_code":
                level.code,

            "group_id":
                group.id,
        },
    )


    # Даёт Practice понять,
    # что он открыт из нового /learn/.
    url += "?a1_module=1"


    result.update(
        {
            "available":
                True,

            "completed":
                bool(
                    session
                    and
                    session.is_completed
                ),

            "started":
                session is not None,

            "url":
                url,
        }
    )


    return result


@register.simple_tag
def a1_module1_completed(
    module,
    practice_completed=False,
):

    completed = int(
        _value(
            module,
            "steps_completed",
            0,
        )
    )


    if practice_completed:
        completed += 1


    return completed


@register.simple_tag
def a1_module1_percent(
    module,
    practice_completed=False,
):

    old_total = int(
        _value(
            module,
            "total_steps",
            0,
        )
    )

    completed = int(
        _value(
            module,
            "steps_completed",
            0,
        )
    )


    total = (
        old_total
        +
        1
    )


    if practice_completed:
        completed += 1


    if total <= 0:
        return 0


    return round(
        completed
        /
        total
        *
        100
    )


@register.simple_tag
def a1_module1_practice_unlocked(
    module,
    tester_mode=False,
    practice_completed=False,
):

    if practice_completed:
        return True


    # toktar343 tester mode:
    # можно сразу проверить Practice.
    if tester_mode:
        return True


    total = int(
        _value(
            module,
            "total_steps",
            0,
        )
    )

    completed = int(
        _value(
            module,
            "steps_completed",
            0,
        )
    )


    return (
        total > 0
        and
        completed >= total
    )
