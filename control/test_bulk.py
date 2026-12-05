from datetime import date
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from .models import Event, FamilyGroup, Personnel, Sector


class BulkImportTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("staff", is_staff=True))

    def template(self, kind):
        response = self.client.get(reverse("import-template", args=[kind]))
        self.assertEqual(response.status_code, 200)
        self.assertIn(f"Plantilla-{kind}.xlsx", response["Content-Disposition"])
        return load_workbook(BytesIO(b"".join(response.streaming_content)))

    def upload(self, book, url, **fields):
        output = BytesIO()
        book.save(output)
        return self.client.post(url, {"file": SimpleUploadedFile("plantilla.xlsx", output.getvalue()), **fields})

    def test_download_fill_and_upload_both_templates(self):
        existing = Personnel.objects.create(rut="12345678-5", name="Nombre anterior")
        master = self.template("personal")
        master["Maestro"].append(["12.345.678-5", "Nombre corregido"])
        master["Maestro"].append(["11111111-1", "Trabajador nuevo"])
        self.assertRedirects(self.upload(master, reverse("personnel-import")), reverse("personnel"))
        existing.refresh_from_db()
        self.assertEqual(existing.name, "Nombre corregido")

        event = Event.objects.create(name="Evento", date=date.today())
        sector = Sector.objects.create(code="001", name="Sector inicial")
        FamilyGroup.objects.create(event=event, sector=sector, person=existing,
                                   rut=existing.rut, name="Nombre histórico", capacity=2)
        book = self.template("asistentes")
        self.assertEqual(book["Sectores"]["A2"].value, "001")
        book["Sectores"].append(["002", "Sector nuevo"])
        book["Asistentes"].append(["002", "11111111-1", 4])
        self.assertRedirects(self.upload(book, reverse("import"), event=event.pk), f"/?event={event.pk}")
        self.assertEqual(event.familygroup_set.count(), 2)
        new = event.familygroup_set.get(rut="11111111-1")
        self.assertEqual((new.sector.code, new.capacity), ("002", 4))
        self.assertEqual(event.familygroup_set.get(rut=existing.rut).name, "Nombre histórico")
        response = self.upload(book, reverse("import"), event=event.pk)
        self.assertContains(response, "ya está inscrito")
        self.assertEqual(event.familygroup_set.count(), 2)

    def test_bad_attendee_row_preserves_event_and_sectors(self):
        event = Event.objects.create(name="Evento", date=date.today())
        Personnel.objects.create(rut="12345678-5", name="Trabajador válido")
        book = self.template("asistentes")
        book["Sectores"].append(["A", "Sector nuevo"])
        book["Asistentes"].append(["A", "12345678-5", 4])
        book["Asistentes"].append(["A", "11111111-1", 3])
        response = self.upload(book, reverse("import"), event=event.pk)
        self.assertContains(response, "Asistentes, fila 3")
        self.assertFalse(event.familygroup_set.exists())
        self.assertFalse(Sector.objects.exists())
