from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Event


class PwaTests(TestCase):
    def test_manifest_worker_and_offline_page_are_public(self):
        manifest = self.client.get(reverse("pwa-manifest"))
        self.assertEqual(manifest["Content-Type"], "application/manifest+json")
        self.assertEqual(manifest.json()["display"], "standalone")
        self.assertEqual([icon["sizes"] for icon in manifest.json()["icons"]], ["192x192", "512x512"])
        worker = self.client.get(reverse("pwa-worker"))
        self.assertEqual(worker["Service-Worker-Allowed"], "/")
        self.assertEqual(worker["Cache-Control"], "no-cache")
        self.assertContains(worker, "GET")
        self.assertContains(worker, "/sin-conexion/")
        self.assertContains(self.client.get(reverse("pwa-offline")), "Sin conexión")

    def test_photo_and_manual_lookup_are_both_available(self):
        self.client.force_login(get_user_model().objects.create_user("operador-pwa"))
        event = Event.objects.create(name="Prueba PWA", date=timezone.localdate())
        for path in [reverse("home"), reverse("service-station", args=[event.pk, "entry"])]:
            response = self.client.get(path)
            self.assertContains(response, "Leer QR desde una foto")
            self.assertContains(response, 'id="lookup-form"')
            self.assertContains(response, 'rel="manifest"')
            self.assertContains(response, "Sin conexión")
