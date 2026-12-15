from pathlib import Path

from django.http import HttpResponse, JsonResponse
from django.templatetags.static import static
from django.views.decorators.http import require_safe


@require_safe
def manifest(request):
    response = JsonResponse(
        {
            "id": "/",
            "name": "Gradivo",
            "short_name": "Gradivo",
            "description": "Английский. Шаг за шагом к большему.",
            "start_url": "/learn/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#FFFFFF",
            "theme_color": "#7851C8",
            "icons": [
                {
                    "src": static(
                        "grammar/pwa/icon-192.png"
                    ),
                    "sizes": "192x192",
                    "type": "image/png",
                    "purpose": "any",
                },
                {
                    "src": static(
                        "grammar/pwa/icon-512.png"
                    ),
                    "sizes": "512x512",
                    "type": "image/png",
                    "purpose": "any",
                },
            ],
        },
        content_type="application/manifest+json",
        json_dumps_params={"ensure_ascii": False},
    )

    response["Cache-Control"] = "no-cache"
    return response


@require_safe
def service_worker(request):
    source = Path(__file__).with_name(
        "service-worker.js"
    )

    response = HttpResponse(
        source.read_text(encoding="utf-8"),
        content_type="application/javascript",
    )

    response["Cache-Control"] = "no-cache"
    response["Service-Worker-Allowed"] = "/"

    return response
