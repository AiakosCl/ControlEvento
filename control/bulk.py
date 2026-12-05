from contextlib import contextmanager
from zipfile import BadZipFile

from django.core.exceptions import ValidationError
from django.db import transaction
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .importer import code, import_workbook, read_sheet
from .models import Event, FamilyGroup, Personnel, Sector
from .rut import normalize_rut

PERSONNEL_HEADERS = ["PersonaID", "Nombre"]
ATTENDEE_HEADERS = ["AreaID", "PersonaID", "Asistentes"]
SECTOR_HEADERS = ["AreaID", "NombreArea"]


@contextmanager
def open_sheet(source):
    try:
        book = load_workbook(source, data_only=True, read_only=True)
    except (BadZipFile, InvalidFileException, OSError, ValueError, KeyError) as exc:
        raise ValidationError("No se pudo leer el archivo XLSX.") from exc
    try:
        yield book
    finally:
        book.close()


def row_rut(value, sheet, row):
    try:
        return normalize_rut(value)
    except ValidationError as exc:
        raise ValidationError(f"{sheet}, fila {row}: {exc.messages[0]}") from exc


@transaction.atomic
def import_personnel(source):
    with open_sheet(source) as book:
        rows = read_sheet(book, "Maestro", PERSONNEL_HEADERS)
    if not rows:
        raise ValidationError("La hoja Maestro está vacía. Agrega al menos una persona.")
    people = {}
    for row, (value, raw_name) in rows:
        rut = row_rut(value, "Maestro", row)
        name = raw_name.strip() if isinstance(raw_name, str) else ""
        if not name or len(name) > 200:
            raise ValidationError(f"Maestro, fila {row}: escribe un nombre de hasta 200 caracteres.")
        if rut in people and people[rut] != name:
            raise ValidationError(f"Maestro, fila {row}: el RUT {rut} aparece con nombres distintos.")
        people[rut] = name

    created = updated = unchanged = 0
    for rut, name in people.items():
        person, is_new = Personnel.objects.get_or_create(rut=rut, defaults={"name": name})
        if is_new:
            created += 1
        elif person.name != name:
            person.name = name
            person.save(update_fields=["name"])
            updated += 1
        else:
            unchanged += 1
    return created, updated, unchanged


def import_event_list(source, *, event_id):
    with open_sheet(source) as book:
        legacy = "Maestro" in book.sheetnames or "Areas" in book.sheetnames
        if not legacy:
            rows = read_sheet(book, "Asistentes", ATTENDEE_HEADERS)
            sectors = read_sheet(book, "Sectores", SECTOR_HEADERS) if "Sectores" in book.sheetnames else []
    if legacy:
        source.seek(0)
        return import_workbook(source, event_id=event_id)
    return save_event_list(event_id, rows, sectors)


@transaction.atomic
def save_event_list(event_id, rows, sector_rows):
    event = Event.objects.get(pk=event_id)
    if not rows:
        raise ValidationError("La hoja Asistentes está vacía. Agrega al menos un grupo.")
    existing = set(event.familygroup_set.values_list("rut", flat=True))
    sectors = Sector.objects.in_bulk(field_name="code")
    new_sectors = {}
    for row, (value, raw_name) in sector_rows:
        key = code(value)
        name = raw_name.strip() if isinstance(raw_name, str) else ""
        if not key or len(key) > 100 or not name or len(name) > 160:
            raise ValidationError(f"Sectores, fila {row}: indica un código y un nombre válidos.")
        if key in sectors:
            continue
        if key in new_sectors and new_sectors[key] != name:
            raise ValidationError(f"Sectores, fila {row}: el código {key} aparece con nombres distintos.")
        new_sectors[key] = name

    entries = {}
    for row, (raw_area, raw_rut, quantity) in rows:
        rut = row_rut(raw_rut, "Asistentes", row)
        area = code(raw_area)
        if rut in entries:
            raise ValidationError(f"Asistentes, fila {row}: el trabajador está repetido en el archivo.")
        if rut in existing:
            raise ValidationError(f"Asistentes, fila {row}: el trabajador ya está inscrito en este evento.")
        if area not in sectors and area not in new_sectors:
            raise ValidationError(f"Asistentes, fila {row}: el sector no existe. Usa un código de la hoja Sectores o agrega allí un sector nuevo.")
        if type(quantity) not in (int, float) or not 1 <= quantity <= 1000 or int(quantity) != quantity:
            raise ValidationError(f"Asistentes, fila {row}: indica una cantidad entera entre 1 y 1000.")
        entries[rut] = (row, area, int(quantity))

    people = Personnel.objects.in_bulk(entries.keys(), field_name="rut")
    for rut, (row, _, _) in entries.items():
        if rut not in people:
            raise ValidationError(f"Asistentes, fila {row}: el RUT no está en el maestro de personal.")
    for key, name in new_sectors.items():
        sectors[key] = Sector.objects.create(code=key, name=name)
    FamilyGroup.objects.bulk_create([
        FamilyGroup(event=event, person=people[rut], rut=rut, name=people[rut].name,
                    sector=sectors[area], capacity=quantity)
        for rut, (_, area, quantity) in entries.items()
    ])
    quantities = [entry[2] for entry in entries.values()]
    return event, {
        "groups": len(entries),
        "capacity": sum(quantities),
        "additional": sum(max(quantity - 2, 0) for quantity in quantities),
        "new_sectors": len(new_sectors),
    }
