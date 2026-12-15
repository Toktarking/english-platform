import hashlib
import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.cache import never_cache

from .models import PushSubscription
from .services import public_key, valid_endpoint, decode_key


@login_required
@require_GET
@never_cache
def configuration(request):
    if request.user.get_username() != "toktar":
        return JsonResponse({"error": "Unavailable"}, status=403)

    return JsonResponse({
        "publicKey": public_key(),
    })


@login_required
@require_POST
def subscribe(request):
    if request.user.get_username() != "toktar":
        return JsonResponse({"error": "Unavailable"}, status=403)

    try:
        data = json.loads(request.body)
        endpoint = data["endpoint"]
        keys = data["keys"]

        if not valid_endpoint(endpoint):
            raise ValueError()

        p256dh = keys["p256dh"]
        auth = keys["auth"]

        if len(p256dh) > 255 or len(auth) > 255:
            raise ValueError()

        if len(decode_key(p256dh)) != 65:
            raise ValueError()

        if len(decode_key(auth)) != 16:
            raise ValueError()

    except (ValueError, KeyError, TypeError, AttributeError):
        return JsonResponse({"error": "Invalid subscription"}, status=400)

    subscription, _ = PushSubscription.objects.update_or_create(
        endpoint_hash=hashlib.sha256(endpoint.encode()).hexdigest(),
        defaults={
            "user": request.user,
            "endpoint": endpoint,
            "p256dh": p256dh,
            "auth": auth,
        }
    )

    return JsonResponse({
        "ok": True,
        "device": subscription.pk,
    })


@login_required
@require_POST
def unsubscribe(request):
    if request.user.get_username() != "toktar":
        return JsonResponse({"error": "Unavailable"}, status=403)

    try:
        endpoint = json.loads(request.body)["endpoint"]

        if not isinstance(endpoint, str):
            raise ValueError()

    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "Invalid request"}, status=400)

    PushSubscription.objects.filter(
        user=request.user,
        endpoint_hash=hashlib.sha256(endpoint.encode()).hexdigest(),
    ).delete()

    return JsonResponse({"ok": True})
