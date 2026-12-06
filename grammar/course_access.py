from functools import lru_cache

from django.db import DatabaseError
from django.db.models import Q
from django.utils import timezone

from grammar.models import (
    CourseAccess,
    CourseProduct,
)


A1_FULL = "A1_FULL"


def is_access_bypass_user(user):
    if not user or not user.is_authenticated:
        return False

    # TEMP_PAYMENT_TEST_TOKTAR343_V1
    #
    # Admins сохраняют unrestricted access,
    # НО toktar343 специально проходит обычную
    # проверку оплаты для тестирования paywall.
    if user.username == "toktar343":
        return False

    return (
        user.is_staff
        or user.is_superuser
    )


def get_product(code):
    if code == A1_FULL:
        product, _ = CourseProduct.objects.get_or_create(
            code=A1_FULL,
            defaults={
                "title": "Gradivo English A1",
                "level": "A1",
                "price": 1990,
                "currency": "KZT",
                "is_active": True,
            },
        )
        return product

    return CourseProduct.objects.get(
        code=code,
    )


def has_course_access(user, product_code):
    if is_access_bypass_user(user):
        return True

    if not user or not user.is_authenticated:
        return False

    try:
        product = (
            CourseProduct.objects
            .filter(
                code=product_code,
                is_active=True,
            )
            .first()
        )

        if product is None:
            return False

        now = timezone.now()

        return (
            CourseAccess.objects
            .filter(
                user=user,
                product=product,
                is_active=True,
            )
            .filter(
                Q(expires_at__isnull=True)
                |
                Q(expires_at__gt=now)
            )
            .exists()
        )

    except DatabaseError:
        # Fail-open during deployment before migration.
        # Commerce must never make the learning site unavailable.
        return True


@lru_cache(maxsize=1)
def _a1_maps():
    from grammar.a1_course_view import curriculum

    data = curriculum()

    vocab = {
        int(row["number"]): int(row["module"])
        for row in data["vocabulary"]
    }

    grammar = {
        int(row["original_order"]): int(row["module"])
        for row in data["grammar"]
    }

    return grammar, vocab


def a1_module_for_grammar_order(original_order):
    grammar, _ = _a1_maps()

    try:
        return grammar.get(int(original_order))
    except (TypeError, ValueError):
        return None


def a1_module_for_vocabulary(number):
    _, vocab = _a1_maps()

    try:
        return vocab.get(int(number))
    except (TypeError, ValueError):
        return None


def a1_module_requires_purchase(module_number):
    try:
        return int(module_number) >= 2
    except (TypeError, ValueError):
        return False



# GRADIVO_GRANT_ACCESS_V1
def grant_course_access(
    user,
    product,
    source_purchase=None,
):
    access, _ = CourseAccess.objects.get_or_create(
        user=user,
        product=product,
        defaults={
            "source_purchase": source_purchase,
            "is_active": True,
        },
    )

    changed = False

    if not access.is_active:
        access.is_active = True
        changed = True

    if (
        source_purchase is not None
        and
        access.source_purchase_id
        !=
        source_purchase.id
    ):
        access.source_purchase = source_purchase
        changed = True

    if changed:
        access.save()

    return access
