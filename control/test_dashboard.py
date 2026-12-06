from datetime import timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Event, FamilyGroup, Personnel, Sector
from .services import redeem, void_redemption


class BentoDashboardTests(TestCase):
    def test_event_metrics_and_activity_use_live_records(self):
        user = get_user_model().objects.create_user("staff", is_staff=True)
        self.client.force_login(user)
        today = timezone.localdate()
        event = Event.objects.create(name="Evento de prueba", date=today)
        other = Event.objects.create(name="Evento distinto", date=today)
        worker = Personnel.objects.create(name="Titular", rut="12345678-5")
        sector = Sector.objects.create(name="Sector", code="S")
        group = FamilyGroup.objects.create(event=event, sector=sector, person=worker,
                                           name=worker.name, rut=worker.rut, capacity=8)
        other_group = FamilyGroup.objects.create(event=other, sector=sector, person=worker,
                                                 name=worker.name, rut=worker.rut, capacity=8)

        def entry(registration, amount):
            record, _ = redeem(group_id=registration.pk, service="entry", quantity=amount,
                               request_id=uuid4(), operator=user)
            return record

        previous = entry(group, 1)
        type(previous).objects.filter(pk=previous.pk).update(created_at=timezone.now() - timedelta(days=1))
        entry(group, 2)
        canceled = entry(group, 3)
        void_redemption(canceled.pk, operator=user, reason="Corrección de prueba")
        entry(other_group, 4)
        response = self.client.get(reverse("home"), {"event": event.pk})
        self.assertEqual(response.context["today_entries"], 2)
        self.assertEqual(response.context["yesterday_entries"], 1)
        self.assertEqual(response.context["entry_total"], 3)
        self.assertEqual(response.context["entry_pending"], 5)
        self.assertEqual([point["quantity"] for point in response.context["weekly"]], [0, 0, 0, 0, 0, 1, 2])
        self.assertContains(response, "Escanear QR")
        self.assertContains(response, "Registro manual")
        self.assertContains(response, "Anulado", count=1)
        self.assertContains(response, 'id="lookup-form"')
        self.assertEqual(len(response.context["recent"]), 3)

    def test_empty_dashboard_avoids_camera_and_shows_event_creation(self):
        self.client.force_login(get_user_model().objects.create_user("staff", is_staff=True))
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Crear primer evento")
        self.assertNotContains(response, 'id="scan-start"')
