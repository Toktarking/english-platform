from django.db import DatabaseError
from django.utils import timezone

from grammar.models import UserActivityDay


class UserActivityDayMiddleware:
    """
    Records at most one activity row per learner per calendar day.

    The session flag prevents a DB query on every page view.
    Staff/admin traffic is intentionally excluded.
    """

    SESSION_KEY = "gradivo_activity_date_v1"

    EXCLUDED_PREFIXES = (
        "/static/",
        "/media/",
        "/admin/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        self._record(request)
        return self.get_response(request)

    def _record(self, request):
        user = getattr(request, "user", None)

        if not user or not user.is_authenticated:
            return

        if user.is_staff or user.is_superuser:
            return

        if request.path.startswith(self.EXCLUDED_PREFIXES):
            return

        today = timezone.localdate()
        today_iso = today.isoformat()

        try:
            if request.session.get(self.SESSION_KEY) == today_iso:
                return

            UserActivityDay.objects.get_or_create(
                user=user,
                date=today,
            )

            request.session[self.SESSION_KEY] = today_iso

        except DatabaseError:
            # Important during deployment:
            # new code may start before the migration has been applied.
            # Analytics must never make the learning platform unavailable.
            return
