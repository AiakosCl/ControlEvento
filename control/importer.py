from zipfile import BadZipFile
from openpyxl import load_workbook
from django.core.exceptions import ValidationError
from django.db import transaction
from .models import Event, FamilyGroup, Personnel, Sector
from .rut import normalize_rut


def code(value):
    return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value or "").strip()


def read_sheet(book, name, headers):
    if name not in book.sheetnames:
        raise ValidationError(f"Falta la hoja {name}.")
    sheet = book[name]
    if sheet.max_row > 20000 or sheet.max_column > 30:
        raise ValidationError(f"La hoja {name} excede el tamaño permitido.")
    rows = list(sheet.values)
    if not rows or tuple(rows[0][:len(headers)]) != tuple(headers):
        raise ValidationError(f"Encabezados incorrectos en {name}: se espera {', '.join(headers)}.")
    return [(n, row[:len(headers)]) for n, row in enumerate(rows[1:], 2) if any(v is not None for v in row)]


@transaction.atomic
def import_workbook(source, *, event_name=None, event_date=None, event_id=None):
    """Valida todo antes de crear una actividad; nunca modifica una ya importada."""
    try:
        book = load_workbook(source, data_only=True, read_only=True)
    except (BadZipFile, OSError, ValueError, KeyError):
        raise ValidationError("No se pudo leer el archivo XLSX.")
    try:
        areas = {}
        for n, (raw, name) in read_sheet(book, "Areas", ["AreaID", "NombreArea"]):
            key = code(raw)
            if not key or not str(name or "").strip():
                raise ValidationError(f"Areas, fila {n}: falta código o nombre.")
            if key in areas:
                raise ValidationError(f"Areas, fila {n}: código repetido.")
            areas[key] = str(name).strip()
        people, duplicates, first_rows, conflicts = {}, 0, {}, []
        for n, (raw, name) in read_sheet(book, "Maestro", ["PersonaID", "Nombre"]):
            rut = normalize_rut(raw)
            name = str(name or "").strip()
            if not name:
                raise ValidationError(f"Maestro, fila {n}: falta nombre.")
            if rut in people:
                if people[rut] != name:
                    conflicts.append(f'RUT {rut}: fila {first_rows[rut]}: «{people[rut]}»; fila {n}: «{name}».')
                duplicates += 1
            first_rows.setdefault(rut, n)
            people.setdefault(rut, name)
        if conflicts:
            raise ValidationError(["Maestro: corrige los RUT con nombres contradictorios antes de importar.", *conflicts])
        groups, seen, declared_total = [], set(), None
        for n, (raw_area, raw_rut, quantity) in read_sheet(book, "Asistentes", ["AreaID", "PersonaID", "Asistentes"]):
            if raw_area is None and raw_rut is None:
                if declared_total is not None or type(quantity) not in (int, float) or int(quantity) != quantity:
                    raise ValidationError(f"Asistentes, fila {n}: total inválido.")
                declared_total = int(quantity)
                continue
            rut, area = normalize_rut(raw_rut), code(raw_area)
            if rut in seen:
                raise ValidationError(f"Asistentes, fila {n}: trabajador repetido.")
            if rut not in people or area not in areas:
                raise ValidationError(f"Asistentes, fila {n}: trabajador o sector no existe en los maestros.")
            if type(quantity) not in (int, float) or int(quantity) != quantity or not 1 <= quantity <= 1000:
                raise ValidationError(f"Asistentes, fila {n}: cantidad debe ser entera entre 1 y 1000.")
            seen.add(rut)
            groups.append((rut, area, int(quantity)))
        if not groups:
            raise ValidationError("No hay inscripciones para importar.")
        total = sum(g[2] for g in groups)
        if declared_total is not None and declared_total != total:
            raise ValidationError("La suma de asistentes no coincide con el total de la planilla.")
        if event_id is not None:
            try:
                event = Event.objects.get(pk=event_id)
            except Event.DoesNotExist:
                raise ValidationError("El evento seleccionado no existe.")
            if event.familygroup_set.exists():
                raise ValidationError("El evento ya tiene asistentes. La carga fue cancelada para conservar la lista existente.")
        else:
            if not event_name or not event_name.strip() or len(event_name.strip()) > 160 or not event_date:
                raise ValidationError("Selecciona un evento o indica nombre y fecha válidos.")
            event = Event.objects.create(name=event_name.strip(), date=event_date)
        sectors = {}
        for key, name in areas.items():
            sector, _ = Sector.objects.update_or_create(code=key, defaults={"name": name})
            sectors[key] = sector
        personnel = {}
        for rut, name in people.items():
            person, _ = Personnel.objects.update_or_create(rut=rut, defaults={"name": name})
            personnel[rut] = person
        FamilyGroup.objects.bulk_create([FamilyGroup(event=event, person=personnel[rut], rut=rut, name=people[rut], sector=sectors[area], capacity=q) for rut, area, q in groups])
        return event, {"groups": len(groups), "capacity": total, "included": sum(min(q, 2) for _, _, q in groups), "additional": sum(max(q - 2, 0) for _, _, q in groups), "duplicates": duplicates, "personnel": len(personnel), "sectors": len(sectors)}
    finally:
        book.close()
