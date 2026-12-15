import os
import json
import base64
from urllib.parse import urlsplit

import requests
from cryptography.hazmat.primitives import serialization
from pywebpush import webpush
from django.templatetags.static import static


def private_key():
    return os.environ.get("GRADIVO_VAPID_PRIVATE_KEY", "")


def decode_key(value):
    return base64.b64decode(
        value + "=" * (-len(value) % 4),
        altchars=b"-_",
        validate=True,
    )


def public_key():
    key = private_key()

    if not key:
        return ""

    private = serialization.load_der_private_key(
        decode_key(key),
        password=None,
    )

    public = private.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )

    return base64.urlsafe_b64encode(public).decode().rstrip("=")


def valid_endpoint(endpoint):
    if not isinstance(endpoint, str) or len(endpoint) > 4096:
        return False

    try:
        url = urlsplit(endpoint)
        host = url.hostname or ""

        trusted = (
            host == "fcm.googleapis.com"
            or host == "updates.push.services.mozilla.com"
            or host.endswith(".push.apple.com")
            or host.endswith(".notify.windows.com")
        )

        return (
            url.scheme == "https"
            and trusted
            and url.port in (None, 443)
            and not url.username
            and not url.password
            and not url.fragment
        )

    except ValueError:
        return False


class PushSession(requests.Session):
    def request(self, *args, **kwargs):
        kwargs["allow_redirects"] = False
        return super().request(*args, **kwargs)


def send_notification(subscription, title, body):
    if not valid_endpoint(subscription.endpoint):
        raise ValueError("Unsupported push endpoint")

    with PushSession() as session:
        return webpush(
            subscription_info={
                "endpoint": subscription.endpoint,
                "keys": {
                    "p256dh": subscription.p256dh,
                    "auth": subscription.auth,
                },
            },
            data=json.dumps({
                "title": title,
                "body": body,
                "icon": static("grammar/pwa/icon-192.png"),
                "tag": "gradivo-reminder",
            }, ensure_ascii=False),
            vapid_private_key=private_key(),
            vapid_claims={
                "sub": "https://gradivo.kz",
            },
            ttl=300,
            timeout=15,
            requests_session=session,
        )
