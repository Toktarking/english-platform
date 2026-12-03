from django import template

from grammar.a1_module_practice import (
    get_a1_module_carrier_group,
)

from vocabulary.models import (
    UnifiedGroupPracticeSession,
)


register = template.Library()


@register.simple_tag
def a1_module_final_counts(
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


    # Module 1–2 оставляем существующей логике.
    if module_id < 3 or module_id > 9:
        return {
            "enabled": False,
        }


    total_steps = ordinary_total + 1
    steps_completed = ordinary_completed

    practice_completed = False


    if (
        user
        and
        user.is_authenticated
    ):

        group = (
            get_a1_module_carrier_group(
                module_id
            )
        )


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


    if practice_completed:
        steps_completed += 1


    progress_percent = (
        round(
            steps_completed
            /
            total_steps
            *
            100
        )
        if total_steps
        else 0
    )


    return {
        "enabled":
            True,

        "total_steps":
            total_steps,

        "steps_completed":
            steps_completed,

        "practice_completed":
            practice_completed,

        "progress_percent":
            progress_percent,
    }
