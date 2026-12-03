from django import template

from grammar.a1_module2_gate import (
    get_module2_practice_gate,
)


register = template.Library()


@register.simple_tag
def a1_module2_gate(
    user,
):

    return get_module2_practice_gate(
        user
    )
