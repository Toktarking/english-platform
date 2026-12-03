import re

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse

from grammar.course_access import (
    A1_FULL,
    a1_module_for_grammar_order,
    a1_module_for_vocabulary,
    a1_module_requires_purchase,
    has_course_access,
    is_access_bypass_user,
)


class CourseAccessMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):

        if not getattr(
            settings,
            "GRADIVO_PAYWALL_ENABLED",
            False,
        ):
            return self.get_response(request)

        user = getattr(request, "user", None)

        if (
            not user
            or not user.is_authenticated
            or is_access_bypass_user(user)
        ):
            return self.get_response(request)

        if has_course_access(
            user,
            A1_FULL,
        ):
            return self.get_response(request)

        path = request.path

        # Payment / auth / admin pages must stay accessible.
        if (
            path.startswith("/payments/")
            or path.startswith("/accounts/")
            or path.startswith("/admin/")
            or path == "/learn/a1/upgrade/"
            or path.startswith("/static/")
            or path.startswith("/media/")
        ):
            return self.get_response(request)

        # ----------------------------------------------------
        # Once Module 1 + Practice 1 are fully completed,
        # the normal home becomes the paywall.
        # ----------------------------------------------------

        if path in (
            "/learn/",
            "/learn/a1/",
        ):
            try:
                from grammar.a1_module_gate import (
                    get_module1_practice_gate,
                )

                gate = get_module1_practice_gate(
                    user
                )

                if gate.get(
                    "practice_completed"
                ):
                    return redirect(
                        "a1_paywall"
                    )

            except Exception:
                # Never break the site because of paywall logic.
                pass

        # ----------------------------------------------------
        # Direct A1 module practice URL
        # ----------------------------------------------------

        match = re.match(
            r"^/learn/a1/module/(\d+)/",
            path,
        )

        if match:
            module_number = int(
                match.group(1)
            )

            if a1_module_requires_purchase(
                module_number
            ):
                return redirect(
                    "a1_paywall"
                )

        # ----------------------------------------------------
        # Direct Vocabulary URL
        # ----------------------------------------------------

        match = re.match(
            r"^/learn/a1/vocabulary/(\d+)/",
            path,
        )

        if match:
            lesson_number = int(
                match.group(1)
            )

            module_number = (
                a1_module_for_vocabulary(
                    lesson_number
                )
            )

            if a1_module_requires_purchase(
                module_number
            ):
                return redirect(
                    "a1_paywall"
                )

        # ----------------------------------------------------
        # Direct new Grammar itinerary URL
        # ----------------------------------------------------

        match = re.match(
            r"^/learn/a1/grammar/(\d+)/",
            path,
        )

        if match:
            original_order = int(
                match.group(1)
            )

            module_number = (
                a1_module_for_grammar_order(
                    original_order
                )
            )

            if a1_module_requires_purchase(
                module_number
            ):
                return redirect(
                    "a1_paywall"
                )

        # ----------------------------------------------------
        # Old Grammar slug URLs must not bypass the paywall.
        # Includes final/restart/progress endpoints.
        # ----------------------------------------------------

        match = re.match(
            r"^/grammar/([^/]+)/",
            path,
        )

        if match:
            slug = match.group(1)

            try:
                from grammar.models import GrammarLesson

                lesson = (
                    GrammarLesson.objects
                    .filter(
                        slug=slug,
                        level="A1",
                    )
                    .only(
                        "order",
                    )
                    .first()
                )

                if lesson:
                    module_number = (
                        a1_module_for_grammar_order(
                            lesson.order
                        )
                    )

                    if a1_module_requires_purchase(
                        module_number
                    ):
                        return redirect(
                            "a1_paywall"
                        )

            except Exception:
                pass

        # ----------------------------------------------------
        # Existing unified module-practice engine.
        # ----------------------------------------------------

        raw_module = request.GET.get(
            "a1_module"
        )

        if (
            raw_module
            and
            a1_module_requires_purchase(
                raw_module
            )
        ):
            return redirect(
                "a1_paywall"
            )

        return self.get_response(request)
