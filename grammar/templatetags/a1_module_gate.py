from django import template

from grammar.a1_module_gate import (
    get_module1_practice_gate,
)


register = template.Library()


@register.simple_tag
def a1_module1_gate(user):

    return get_module1_practice_gate(
        user
    )
