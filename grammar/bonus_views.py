from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from grammar.models import (
    BonusLedger,
)


@login_required
@require_POST
def bonus_seen(
    request,
    entry_id,
):
    entry = get_object_or_404(
        BonusLedger,
        id=entry_id,
        wallet__user=request.user,
        entry_type=BonusLedger.Type.EARN,
    )

    if not entry.is_seen:
        entry.is_seen = True
        entry.seen_at = timezone.now()

        entry.save(
            update_fields=[
                "is_seen",
                "seen_at",
            ]
        )

    return JsonResponse(
        {
            "success": True,
        }
    )
