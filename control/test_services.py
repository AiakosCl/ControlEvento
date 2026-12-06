from datetime import date
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .models import Event, FamilyGroup, Personnel, ServiceDefinition, ServiceSlot, Sector
from .services import counts, redeem, void_redemption


class DynamicServiceTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user("admin", is_staff=True)
        self.operator = get_user_model().objects.create_user("operator")
        self.event = Event.objects.create(name="Evento", date=date.today())
        self.other = Event.objects.create(name="Otro evento", date=date.today())
        person = Personnel.objects.create(name="Persona de prueba", rut="12345678-5")
        sector = Sector.objects.create(name="Sector de prueba", code="T")
        self.group = FamilyGroup.objects.create(event=self.event, person=person, sector=sector,
                                                name=person.name, rut=person.rut, capacity=4)
        self.client.force_login(self.staff)

    def record(self, service, number, token=None):
        return redeem(group_id=self.group.pk, service=service, quantity=number,
                      request_id=token or uuid4(), operator=self.operator)[0]

    def test_create_configure_and_record_custom_service(self):
        response = self.client.post(reverse("service-catalog"), {
            "code": "colacion", "name": "Colación", "position": 40,
            "presentation": '{"icon":"★","button_text":"Entregar colación"}',
        })
        self.assertRedirects(response, reverse("service-catalog"))
        definition = ServiceDefinition.objects.get(code="colacion")
        entry = ServiceDefinition.objects.get(code="entry")
        path = reverse("event-services", args=[self.event.pk])
        self.assertContains(self.client.post(path, {"enabled": [definition.pk], "requires_entry": [definition.pk]}), "Habilita Ingreso")
        self.assertRedirects(self.client.post(path, {"enabled": [entry.pk, definition.pk], "requires_entry": [definition.pk]}), f"/?event={self.event.pk}")
        station = reverse("service-station", args=[self.event.pk, "colacion"])
        self.assertContains(self.client.get(f"/?event={self.event.pk}"), "Colación")
        self.assertEqual(self.client.get(reverse("service-station", args=[self.other.pk, "colacion"])).status_code, 404)
        with self.assertRaises(ValidationError):
            self.record("colacion", 1)
        self.record("entry", 2)
        response = self.client.post(station, {"action": "lookup", "rut": self.group.rut})
        self.assertContains(response, "Entregar colación")
        self.record("colacion", 2)
        self.assertEqual(counts(self.group)["colacion"], 2)
        self.assertContains(self.client.get(reverse("export", args=[self.event.pk])), "Titulares")

    def test_void_releases_existing_slot_and_preserves_audit(self):
        token = uuid4()
        first = self.record("entry", 2, token)
        second = self.record("entry", 2)
        self.assertTrue(void_redemption(first.pk, operator=self.staff, reason="Cantidad errónea"))
        self.assertFalse(void_redemption(first.pk, operator=self.staff, reason="No debe reemplazarse"))
        self.record("entry", 2)
        first.refresh_from_db()
        self.assertEqual(first.voided_by_id, self.staff.pk)
        self.assertEqual(first.void_reason, "Cantidad errónea")
        self.assertEqual(counts(self.group)["entry"], 4)
        self.assertEqual(ServiceSlot.objects.filter(redemption=first, released_at__isnull=False).count(), 2)
        self.assertEqual(ServiceSlot.objects.filter(redemption=second, released_at__isnull=True).count(), 2)
        self.assertEqual(ServiceSlot.objects.filter(group=self.group, released_at__isnull=True).count(), 4)
        with self.assertRaisesMessage(ValidationError, "fue anulado"):
            self.record("entry", 2, token)
        self.assertContains(self.client.get(reverse("service-station", args=[self.event.pk, "entry"])), "Cantidad errónea")

    def test_void_checks_permissions_and_dependencies_even_when_service_disabled(self):
        entry = self.record("entry", 2)
        meal = self.record("breakfast", 2)
        self.event.services.filter(definition__code="breakfast").update(enabled=False)
        path = reverse("void-record", args=[entry.pk])
        self.client.force_login(self.operator)
        self.assertEqual(self.client.post(path, {"reason": "Error"}).status_code, 302)
        entry.refresh_from_db()
        self.assertIsNone(entry.voided_at)
        self.client.force_login(self.staff)
        self.assertContains(self.client.post(path, {"reason": "Error"}), "Desayuno")
        self.client.post(reverse("void-record", args=[meal.pk]), {"reason": "Error en entrega"})
        self.assertRedirects(self.client.post(path, {"reason": "Error en ingreso"}), reverse("group", args=[self.group.pk]))
        self.assertEqual(counts(self.group)["entry"], 0)

    def test_feedback_uses_server_outcome(self):
        path = reverse("service-station", args=[self.event.pk, "entry"])
        self.assertContains(self.client.post(path, {"action": "lookup", "rut": "11111111-1"}), "sound-rejected")
        response = self.client.post(path, {"action": "redeem", "group_id": self.group.pk,
                                          "quantity": 1, "request_id": uuid4()}, follow=True)
        self.assertContains(response, "sound-success")
