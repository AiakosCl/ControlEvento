import hashlib
import json

from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.http import require_safe


@require_safe
def manifest(request):
    return JsonResponse({
        "id": "/",
        "name": "ControlIngresos",
        "short_name": "ControlIngresos",
        "lang": "es-CL",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#101925",
        "theme_color": "#111d29",
        "icons": [
            {"src": static(f"pwa/icon-{size}.png"), "sizes": f"{size}x{size}", "type": "image/png", "purpose": "any maskable"}
            for size in (192, 512)
        ],
    }, content_type="application/manifest+json")


@require_safe
def offline(request):
    return render(request, "control/offline.html")


@require_safe
def worker(request):
    fallback = reverse("pwa-offline")
    assets = [static(path) for path in (
        "control/app.css", "control/dashboard.css", "control/scanner.css",
        "control/scanner.js", "control/register.js", "control/sound.js", "control/pwa.js",
        "vendor/zxing-browser.min.js", "pwa/icon-192.png", "pwa/icon-512.png",
    )]
    version = hashlib.sha256(json.dumps([fallback, *assets]).encode()).hexdigest()[:16]
    response = render(request, "control/service_worker.js", {
        "version": version, "assets": json.dumps(assets), "offline": json.dumps(fallback),
    }, content_type="application/javascript")
    response["Cache-Control"] = "no-cache"
    response["Service-Worker-Allowed"] = "/"
    return response
