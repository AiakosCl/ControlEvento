import io
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from openpyxl import Workbook
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase
from .importer import import_workbook
from .models import Event, FamilyGroup, Personnel, Redemption, Sector, ServiceSlot
from .rut import normalize_rut, rut_from_input
from .services import counts, redeem


def workbook_bytes(*, duplicate=False, conflict=False, capacity=4):
    book = Workbook()
    sheet = book.active
    sheet.title = "Asistentes"
    sheet.append(["AreaID", "PersonaID", "Asistentes"])
    sheet.append([3700, "12345678-5", capacity])
    sheet.append([None, None, capacity])
    master = book.create_sheet("Maestro")
    master.append(["PersonaID", "Nombre"])
    master.append(["12.345.678-5", "Trabajador de prueba"])
    if duplicate or conflict:
        master.append(["12345678-5", "Otro nombre" if conflict else "Trabajador de prueba"])
    areas = book.create_sheet("Areas")
    areas.append(["AreaID", "NombreArea"])
    areas.append([3700, "Sector de prueba"])
    stream = io.BytesIO()
    book.save(stream)
    stream.seek(0)
    return stream


class RutTests(TestCase):
    def test_normalizes_and_checks_digit(self):
        self.assertEqual(normalize_rut("12.345.678-5"), "12345678-5")
        with self.assertRaises(ValidationError):
            normalize_rut("12345678-0")

    def test_qr_url_does_not_navigate_and_rejects_unknown_formats(self):
        self.assertEqual(rut_from_input("https://portal.sidiv.registrocivil.cl/docstatus?RUN=12345678-5"), "12345678-5")
        for value in ["https://registrocivil.cl.evil.test/?RUN=12345678-5", "https://registrocivil.cl/?RUN=12345678-5&RUT=12345678-5", "texto desconocido", "https://[bad"]:
            with self.assertRaises(ValidationError):
                rut_from_input(value)


class ImportTests(TestCase):
    def test_complete_masters_include_unregistered_people_and_unused_sectors(self):
        from openpyxl import load_workbook
        book = load_workbook(workbook_bytes())
        book["Maestro"].append(["11111111-1", "Persona sin inscripción"])
        book["Areas"].append(["OTRA", "Área sin asistentes"])
        stream = io.BytesIO()
        book.save(stream)
        stream.seek(0)
        event, report = import_workbook(stream, event_name="Completa", event_date=date.today())
        self.assertEqual((report["personnel"], report["sectors"], report["groups"]), (2, 2, 1))
        self.assertEqual(Personnel.objects.count(), 2)
        self.assertEqual(Sector.objects.count(), 2)
        self.assertFalse(Personnel.objects.get(rut="11111111-1").registrations.exists())
        group = FamilyGroup.objects.get(event=event)
        self.assertEqual(group.person.rut, group.rut)

    def test_reimport_updates_masters_without_duplicating_or_rewriting_old_registration(self):
        from openpyxl import load_workbook
        first, _ = import_workbook(workbook_bytes(), event_name="Primera", event_date=date.today())
        untouched = Personnel.objects.create(rut="11111111-1", name="Fuera del archivo")
        book = load_workbook(workbook_bytes())
        book["Maestro"]["B2"] = "Nombre corregido"
        book["Areas"]["B2"] = "Área corregida"
        stream = io.BytesIO()
        book.save(stream)
        stream.seek(0)
        second, _ = import_workbook(stream, event_name="Segunda", event_date=date.today())
        old, new = FamilyGroup.objects.get(event=first), FamilyGroup.objects.get(event=second)
        self.assertEqual(old.person_id, new.person_id)
        self.assertEqual(old.name, "Trabajador de prueba")
        self.assertEqual(new.name, "Nombre corregido")
        self.assertEqual(old.person.name, "Nombre corregido")
        self.assertEqual(Sector.objects.count(), 1)
        self.assertEqual(old.sector.name, "Área corregida")
        self.assertTrue(Personnel.objects.filter(pk=untouched.pk).exists())

    def test_conflict_message_identifies_rut_rows_and_both_names(self):
        with self.assertRaises(ValidationError) as error:
            import_workbook(workbook_bytes(conflict=True), event_name="Prueba", event_date=date.today())
        message = " ".join(error.exception.messages)
        for value in ["12345678-5", "fila 2", "fila 3", "Trabajador de prueba", "Otro nombre"]:
            self.assertIn(value, message)

    def test_rejected_import_does_not_modify_existing_masters(self):
        import_workbook(workbook_bytes(), event_name="Original", event_date=date.today())
        with self.assertRaises(ValidationError):
            import_workbook(workbook_bytes(conflict=True), event_name="Rechazada", event_date=date.today())
        self.assertEqual(Personnel.objects.get().name, "Trabajador de prueba")
        self.assertEqual(Event.objects.count(), 1)

    def test_total_is_not_an_attendee_and_identical_duplicates_are_ignored(self):
        event, report = import_workbook(workbook_bytes(duplicate=True), event_name="Prueba", event_date=date.today())
        self.assertEqual(report, dict(groups=1, capacity=4, included=2, additional=2, duplicates=1, personnel=1, sectors=1))
        self.assertEqual(FamilyGroup.objects.get().sector.code, "3700")

    def test_conflicting_names_roll_back_everything(self):
        with self.assertRaises(ValidationError):
            import_workbook(workbook_bytes(conflict=True), event_name="Prueba", event_date=date.today())
        self.assertEqual(Event.objects.count(), 0)
        self.assertEqual(Sector.objects.count(), 0)
        self.assertEqual(Personnel.objects.count(), 0)

    def test_invalid_capacity_is_rejected(self):
        for quantity in [0, -1, 2.5, "4", True]:
            with self.assertRaises(ValidationError):
                import_workbook(workbook_bytes(capacity=quantity), event_name="Prueba", event_date=date.today())
        self.assertFalse(Event.objects.exists())

    def test_one_worker_has_one_included_cupo(self):
        event, report = import_workbook(workbook_bytes(capacity=1), event_name="Prueba", event_date=date.today())
        self.assertEqual((report["included"], report["additional"]), (1, 0))


class FlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("operador", password="test-password-only")
        self.event = Event.objects.create(name="Prueba", date=date.today())
        person = Personnel.objects.create(rut="12345678-5", name="Trabajador de prueba")
        self.group = FamilyGroup.objects.create(event=self.event, person=person, sector=Sector.objects.create(code="a", name="Sector A"), rut="12345678-5", name="Trabajador de prueba", capacity=4)

    def redeem(self, service, quantity, token=None):
        return redeem(group_id=self.group.id, service=service, quantity=quantity, request_id=token or uuid.uuid4(), operator=self.user)

    def test_partial_deliveries_and_caps(self):
        self.redeem("entry", 2)
        self.redeem("breakfast", 1)
        self.redeem("breakfast", 1)
        with self.assertRaises(ValidationError):
            self.redeem("breakfast", 1)
        self.redeem("entry", 2)
        self.redeem("breakfast", 2)
        self.redeem("lunch", 4)
        for service in ["entry", "breakfast", "lunch"]:
            with self.assertRaises(ValidationError):
                self.redeem(service, 1)
        self.assertEqual(counts(self.group), dict(entry=4, breakfast=4, lunch=4))
        self.assertEqual(ServiceSlot.objects.count(), 12)

    def test_meals_require_entry(self):
        with self.assertRaises(ValidationError):
            self.redeem("lunch", 1)
        self.assertEqual(Redemption.objects.count(), 0)

    def test_retry_is_idempotent_and_changed_payload_is_rejected(self):
        token = uuid.uuid4()
        first, created = self.redeem("entry", 2, token)
        second, created_again = self.redeem("entry", 2, token)
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(first.pk, second.pk)
        with self.assertRaises(ValidationError):
            self.redeem("entry", 1, token)
        self.assertEqual(counts(self.group)["entry"], 2)

    def test_invalid_requests_never_change_counts(self):
        for service, quantity in [("other", 1), ("entry", 0), ("entry", -1), ("entry", 1.5), ("entry", True)]:
            with self.assertRaises(ValidationError):
                self.redeem(service, quantity)
        self.assertFalse(Redemption.objects.exists())

    def test_login_required_and_csrf(self):
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(self.client.post(f"/grupo/{self.group.pk}/registrar/").status_code, 302)
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(f"/grupo/{self.group.pk}/registrar/", {"quantity": 1}).status_code, 403)

    def test_lookup_detail_dashboard_and_csv(self):
        self.client.force_login(self.user)
        response = self.client.post(f"/actividad/{self.event.pk}/buscar/", {"rut": "12.345.678-5"})
        self.assertRedirects(response, f"/grupo/{self.group.pk}/")
        self.assertContains(self.client.get("/"), "Sector A")
        self.assertContains(self.client.get(f"/grupo/{self.group.pk}/"), "adicionales")
        response = self.client.get(f"/actividad/{self.event.pk}/exportar/")
        self.assertIn(b"12345678-5", response.content)

    def test_post_records_and_get_cannot_mutate(self):
        self.client.force_login(self.user)
        url = f"/grupo/{self.group.pk}/registrar/"
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url, {"service": "entry", "quantity": "4", "request_id": uuid.uuid4()})
        self.assertRedirects(response, f"/grupo/{self.group.pk}/")
        self.assertEqual(counts(self.group)["entry"], 4)

    def test_operator_cannot_import(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/importar/").status_code, 302)

    def test_lookup_is_scoped_to_event(self):
        other = Event.objects.create(name="Otra", date=date.today())
        self.client.force_login(self.user)
        self.client.post(f"/actividad/{other.id}/buscar/", {"rut": self.group.rut})
        self.assertEqual(counts(self.group)["entry"], 0)

    def test_staff_can_import(self):
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)
        file = workbook_bytes(duplicate=True)
        file.name = "BaseAsistentes.xlsx"
        event = Event.objects.create(name="Importada", date=date.today())
        response = self.client.post("/importar/", {"event": event.pk, "file": file})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(FamilyGroup.objects.filter(event=event).count(), 1)
        self.assertEqual(Event.objects.filter(name="Importada").count(), 1)


class ConcurrencyTests(TransactionTestCase):
    def test_two_connections_cannot_overdraw_or_double_retry(self):
        # settings usa un archivo SQLite real para probar el bloqueo y la espera.
        self.assertNotIn("memory", str(connection.settings_dict["NAME"]))
        user = get_user_model().objects.create_user("concurrent")
        event = Event.objects.create(name="Concurrente", date=date.today())
        sector = Sector.objects.create(code="concurrent", name="Concurrente")
        person = Personnel.objects.create(rut="12345678-5", name="Prueba")
        group = FamilyGroup.objects.create(event=event, person=person, sector=sector, rut="12345678-5", name="Prueba", capacity=4)

        def run_pair(group_id, tokens):
            barrier = threading.Barrier(2)
            def worker(token):
                try:
                    operator = get_user_model().objects.get(pk=user.id)
                    barrier.wait(timeout=10)
                    try:
                        _, created = redeem(group_id=group_id, service="entry", quantity=4, request_id=token, operator=operator)
                        return "created" if created else "retry"
                    except ValidationError:
                        return "full"
                finally:
                    connections["default"].close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                return list(pool.map(worker, tokens))

        self.assertCountEqual(run_pair(group.id, [uuid.uuid4(), uuid.uuid4()]), ["created", "full"])
        self.assertEqual(counts(group)["entry"], 4)
        self.assertEqual(ServiceSlot.objects.count(), 4)
        other = Personnel.objects.create(rut="11111111-1", name="Otra prueba")
        second = FamilyGroup.objects.create(event=event, person=other, sector=sector, rut="11111111-1", name="Otra prueba", capacity=4)
        token = uuid.uuid4()
        self.assertCountEqual(run_pair(second.id, [token, token]), ["created", "retry"])
        self.assertEqual(counts(second)["entry"], 4)

class ManagementTests(TestCase):
    def test_command_accepts_event_code(self):
        from django.core.management import call_command
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "asistentes.xlsx"
            path.write_bytes(workbook_bytes().getvalue())
            call_command("import_attendees", str(path), event_code=self.event.code, stdout=io.StringIO())
        self.assertEqual(FamilyGroup.objects.get().event_id, self.event.pk)
        self.assertEqual(Event.objects.count(), 1)

    def test_command_rejects_mixed_destination(self):
        from django.core.management import call_command, CommandError
        with self.assertRaises(CommandError):
            call_command("import_attendees", "unused.xlsx", event_code=self.event.code, name="Otro", stdout=io.StringIO())
        self.assertFalse(FamilyGroup.objects.exists())

    def setUp(self):
        self.staff = get_user_model().objects.create_user("admin-test", is_staff=True)
        self.operator = get_user_model().objects.create_user("operator-test")
        self.client.force_login(self.staff)
        self.event = Event.objects.create(name="Evento inicial", date=date.today())
        self.person = Personnel.objects.create(rut="12345678-5", name="Persona inicial")

    def test_event_create_generates_code_and_goes_to_import(self):
        response = self.client.post("/eventos/nuevo/", {"name": "Evento nuevo", "date": "2027-01-15"})
        event = Event.objects.get(name="Evento nuevo")
        self.assertRegex(event.code, r"^EVT-[0-9A-F]{12}$")
        self.assertNotEqual(event.code, self.event.code)
        self.assertRedirects(response, f"/importar/?event={event.pk}")
        self.assertContains(self.client.get(f"/importar/?event={event.pk}"), event.code)

    def test_event_can_be_opened_by_code(self):
        self.assertRedirects(self.client.get("/", {"code": self.event.code.lower()}), f"/?event={self.event.pk}")
        self.assertContains(self.client.get(f"/?event={self.event.pk}"), self.event.code)

    def test_import_uses_selected_event_and_rejects_a_second_load(self):
        event, _ = import_workbook(workbook_bytes(), event_id=self.event.pk)
        self.assertEqual(event.pk, self.event.pk)
        self.assertEqual(Event.objects.count(), 1)
        with self.assertRaises(ValidationError):
            import_workbook(workbook_bytes(), event_id=self.event.pk)
        self.assertEqual(FamilyGroup.objects.filter(event=event).count(), 1)

    def test_import_form_requires_event(self):
        file = workbook_bytes()
        file.name = "BaseAsistentes.xlsx"
        response = self.client.post("/importar/", {"file": file})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(FamilyGroup.objects.exists())

    def test_personnel_create_edit_search_and_normalized_duplicates(self):
        response = self.client.post("/personal/nuevo/", {"rut": "11.111.111-1", "name": "Persona nueva"})
        self.assertRedirects(response, "/personal/")
        person = Personnel.objects.get(rut="11111111-1")
        self.client.post(f"/personal/{person.pk}/editar/", {"rut": person.rut, "name": "Nombre corregido"})
        person.refresh_from_db()
        self.assertEqual(person.name, "Nombre corregido")
        self.assertContains(self.client.get("/personal/", {"q": "11.111.111-1"}), "Nombre corregido")
        self.client.post("/personal/nuevo/", {"rut": "11.111.111-1", "name": "Duplicada"})
        self.assertEqual(Personnel.objects.filter(rut="11111111-1").count(), 1)

    def test_invalid_rut_is_not_created(self):
        self.client.post("/personal/nuevo/", {"rut": "12345678-0", "name": "Inválida"})
        self.assertEqual(Personnel.objects.count(), 1)

    def test_personnel_delete_requires_confirmation_post(self):
        url = f"/personal/{self.person.pk}/eliminar/"
        self.assertContains(self.client.get(url), "Confirmar eliminación")
        self.assertTrue(Personnel.objects.filter(pk=self.person.pk).exists())
        self.assertRedirects(self.client.post(url), "/personal/")
        self.assertFalse(Personnel.objects.filter(pk=self.person.pk).exists())

    def test_linked_person_cannot_be_deleted_or_change_rut(self):
        sector = Sector.objects.create(code="T", name="Prueba")
        group = FamilyGroup.objects.create(event=self.event, person=self.person, sector=sector, rut=self.person.rut, name=self.person.name, capacity=2)
        self.client.post(f"/personal/{self.person.pk}/eliminar/")
        self.assertTrue(Personnel.objects.filter(pk=self.person.pk).exists())
        self.client.post(f"/personal/{self.person.pk}/editar/", {"rut": "11111111-1", "name": "Nombre actualizado"})
        self.person.refresh_from_db()
        group.refresh_from_db()
        self.assertEqual(self.person.rut, "12345678-5")
        self.assertEqual(self.person.name, "Nombre actualizado")
        self.assertEqual(group.name, "Persona inicial")

    def test_operator_can_view_attendees_and_register_but_not_manage(self):
        self.client.force_login(self.operator)
        for url in ["/eventos/nuevo/", "/personal/", "/personal/nuevo/", f"/personal/{self.person.pk}/editar/", f"/personal/{self.person.pk}/eliminar/"]:
            self.assertEqual(self.client.get(url).status_code, 302)
            self.assertEqual(self.client.post(url, {"name": "No autorizado"}).status_code, 302)
        self.assertEqual(self.client.get(f"/actividad/{self.event.pk}/asistentes/").status_code, 200)
        self.assertTrue(Personnel.objects.filter(pk=self.person.pk).exists())

    def test_attendees_show_link_to_service_registration_and_respect_event(self):
        sector = Sector.objects.create(code="T", name="Prueba")
        group = FamilyGroup.objects.create(event=self.event, person=self.person, sector=sector, rut=self.person.rut, name=self.person.name, capacity=2)
        response = self.client.get(f"/actividad/{self.event.pk}/asistentes/")
        self.assertContains(response, f"/grupo/{group.pk}/")
        self.assertContains(response, "Registrar servicio")
        other = Event.objects.create(name="Otro evento", date=date.today())
        self.assertNotContains(self.client.get(f"/actividad/{other.pk}/asistentes/"), self.person.name)

class AttendeeAndStationTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user("staff-station", is_staff=True)
        self.operator = get_user_model().objects.create_user("operator-station")
        self.event = Event.objects.create(name="Evento QR", date=date.today())
        self.other = Event.objects.create(name="Otro", date=date.today())
        self.person = Personnel.objects.create(rut="12345678-5", name="Trabajador QR")
        self.second = Personnel.objects.create(rut="11111111-1", name="Segundo trabajador")
        self.sector = Sector.objects.create(code="QR", name="Sector QR")
        self.client.force_login(self.staff)

    def create_group(self, event=None):
        return FamilyGroup.objects.create(event=event or self.event, person=self.person, sector=self.sector, rut=self.person.rut, name=self.person.name, capacity=4)

    def station(self, service="entry", event=None):
        return f"/actividad/{(event or self.event).pk}/servicios/{service}/"

    def record(self, group, service="entry", quantity=1, token=None):
        return self.client.post(self.station(service), {"action": "redeem", "group_id": group.pk, "quantity": quantity, "request_id": token or uuid.uuid4()})

    def test_add_edit_and_remove_attendee_preserves_master(self):
        url = f"/actividad/{self.event.pk}/asistentes/nuevo/"
        response = self.client.post(url, {"person": self.person.pk, "sector": self.sector.pk, "capacity": 4})
        self.assertEqual(response.status_code, 302)
        group = FamilyGroup.objects.get(event=self.event)
        self.assertEqual((group.rut, group.name, group.additional), (self.person.rut, self.person.name, 2))
        edit = f"/actividad/{self.event.pk}/asistentes/{group.pk}/editar/"
        self.client.post(edit, {"person": self.second.pk, "sector": self.sector.pk, "capacity": 3})
        group.refresh_from_db()
        self.assertEqual((group.person_id, group.rut, group.capacity), (self.second.pk, self.second.rut, 3))
        delete = f"/actividad/{self.event.pk}/asistentes/{group.pk}/eliminar/"
        self.assertContains(self.client.get(delete), "Confirmar eliminación")
        self.assertTrue(FamilyGroup.objects.filter(pk=group.pk).exists())
        self.client.post(delete)
        self.assertFalse(FamilyGroup.objects.filter(pk=group.pk).exists())
        self.assertTrue(Personnel.objects.filter(pk=self.second.pk).exists())

    def test_same_worker_cannot_be_added_twice(self):
        self.create_group()
        url = f"/actividad/{self.event.pk}/asistentes/nuevo/"
        response = self.client.post(url, {"person": self.person.pk, "sector": self.sector.pk, "capacity": 2})
        self.assertContains(response, "ya está inscrito")
        self.assertEqual(FamilyGroup.objects.count(), 1)

    def test_invalid_capacity_does_not_create_registration(self):
        for value in [0, -1, 1001, "1.5"]:
            self.client.post(f"/actividad/{self.event.pk}/asistentes/nuevo/", {"person": self.person.pk, "sector": self.sector.pk, "capacity": value})
        self.assertFalse(FamilyGroup.objects.exists())

    def test_used_group_protects_identity_deletion_and_capacity_floor(self):
        group = self.create_group()
        redeem(group_id=group.pk, service="entry", quantity=3, request_id=uuid.uuid4(), operator=self.staff)
        url = f"/actividad/{self.event.pk}/asistentes/{group.pk}/editar/"
        response = self.client.post(url, {"person": self.second.pk, "sector": self.sector.pk, "capacity": 2})
        self.assertContains(response, "No puedes reducir")
        group.refresh_from_db()
        self.assertEqual(group.capacity, 4)
        self.client.post(url, {"person": self.second.pk, "sector": self.sector.pk, "capacity": 5})
        group.refresh_from_db()
        self.assertEqual((group.person_id, group.capacity), (self.person.pk, 5))
        self.client.post(f"/actividad/{self.event.pk}/asistentes/{group.pk}/eliminar/")
        self.assertTrue(FamilyGroup.objects.filter(pk=group.pk).exists())
        self.assertEqual(counts(group)["entry"], 3)

    def test_crud_is_scoped_to_event(self):
        group = self.create_group()
        for action in ["editar", "eliminar"]:
            url = f"/actividad/{self.other.pk}/asistentes/{group.pk}/{action}/"
            self.assertEqual(self.client.post(url).status_code, 404)
        self.assertTrue(FamilyGroup.objects.filter(pk=group.pk).exists())

    def test_operator_can_scan_but_cannot_maintain_attendees(self):
        group = self.create_group()
        self.client.force_login(self.operator)
        self.assertContains(self.client.get(self.station()), "Leer QR de cédula")
        for path in ["nuevo/", f"{group.pk}/editar/", f"{group.pk}/eliminar/"]:
            self.assertEqual(self.client.post(f"/actividad/{self.event.pk}/asistentes/{path}").status_code, 302)
        self.assertTrue(FamilyGroup.objects.filter(pk=group.pk).exists())

    def test_qr_lookup_displays_balance_without_registering(self):
        group = self.create_group()
        response = self.client.post(self.station(), {"action": "lookup", "rut": "https://portal.sidiv.registrocivil.cl/docstatus?RUN=12345678-5"})
        self.assertContains(response, self.person.name)
        self.assertEqual(response.context["available"], 4)
        self.assertEqual(response.context["completed"], 0)
        self.assertFalse(Redemption.objects.exists())
        self.assertEqual(response.context["group"].pk, group.pk)

    def test_station_totals_recent_history_and_continuous_flow(self):
        group = self.create_group()
        token = uuid.uuid4()
        response = self.record(group, quantity=2, token=token)
        self.assertRedirects(response, self.station() + "?scan=1")
        page = self.client.get(self.station() + "?scan=1")
        self.assertEqual((page.context["completed"], page.context["pending"]), (2, 2))
        self.assertContains(page, 'data-auto-start="1"')
        self.assertContains(page, self.person.name)
        self.assertEqual(page.context["recent"][0].quantity, 2)
        self.record(group, quantity=2, token=token)
        self.assertEqual(counts(group)["entry"], 2)

    def test_station_meals_only_deliver_available_entered_cupos(self):
        group = self.create_group()
        self.record(group, service="breakfast", quantity=1)
        self.assertFalse(Redemption.objects.exists())
        self.record(group, quantity=2)
        response = self.client.post(self.station("breakfast"), {"action": "lookup", "rut": self.person.rut})
        self.assertEqual(response.context["available"], 2)
        self.record(group, service="breakfast", quantity=2)
        self.record(group, service="breakfast", quantity=1)
        self.assertEqual(counts(group)["breakfast"], 2)
        self.record(group, quantity=2)
        self.record(group, service="breakfast", quantity=2)
        response = self.client.post(self.station("breakfast"), {"action": "lookup", "rut": self.person.rut})
        self.assertContains(response, "ya completó")
        self.assertEqual(response.context["available"], 0)
        self.assertEqual(counts(group), dict(entry=4, breakfast=4, lunch=0))

    def test_wrong_event_or_unknown_qr_cannot_register(self):
        group = self.create_group(event=self.other)
        response = self.record(group)
        self.assertEqual(response.status_code, 404)
        for value in [self.person.rut, "un formato desconocido"]:
            self.client.post(self.station(), {"action": "lookup", "rut": value})
        self.assertFalse(Redemption.objects.exists())

    def test_invalid_service_and_payload(self):
        group = self.create_group()
        self.assertEqual(self.client.get(self.station("invalid")).status_code, 404)
        self.record(group, quantity=-1)
        self.client.post(self.station(), {"action": "redeem", "group_id": group.pk, "quantity": "x", "request_id": "bad"})
        self.assertFalse(Redemption.objects.exists())

    def test_url_selects_service_and_ignores_hidden_service_override(self):
        group = self.create_group()
        self.client.post(self.station("breakfast"), {"action": "redeem", "group_id": group.pk, "quantity": 1, "request_id": uuid.uuid4(), "service": "entry"})
        self.assertFalse(Redemption.objects.exists())
