from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import EventService, FamilyGroup, Redemption, Service, ServiceSlot


def event_services(event, *, enabled_only=True):
    services = event.services.select_related("definition")
    return services.filter(enabled=True) if enabled_only else services


def counts(group):
    rows = group.redemptions.filter(voided_at__isnull=True).values("service").annotate(total=Sum("quantity")).order_by()
    return {**dict.fromkeys(Service.values, 0), **{row["service"]: row["total"] for row in rows}}


def available_slots(group, assignment, totals):
    limit = totals[Service.ENTRY] if assignment.requires_entry else group.capacity
    return max(0, limit - totals.get(assignment.definition.code, 0))


@transaction.atomic
def redeem(*, group_id, service, quantity, request_id, operator):
    # SQLite IMMEDIATE adquiere el bloqueo antes de consultar saldos.
    group = FamilyGroup.objects.get(pk=group_id)
    previous = Redemption.objects.filter(request_id=request_id).first()
    if previous:
        if (previous.group_id, previous.service, previous.quantity, previous.operator_id) != (group.id, service, quantity, operator.id):
            raise ValidationError("La solicitud ya se usó con otros datos. Actualiza la pantalla.")
        if previous.voided_at:
            raise ValidationError("Ese registro fue anulado. Escanea nuevamente para iniciar otro registro.")
        return previous, False
    assignment = event_services(group.event).filter(definition__code=service).first()
    if assignment is None or type(quantity) is not int or quantity < 1:
        raise ValidationError("Selecciona un servicio habilitado y una cantidad válida.")
    available = available_slots(group, assignment, counts(group))
    if quantity > available:
        raise ValidationError(f"Solo quedan {available} cupos disponibles para este servicio. Actualiza la pantalla.")
    occupied = set(ServiceSlot.objects.filter(group=group, service=service, released_at__isnull=True).values_list("number", flat=True))
    free = [number for number in range(1, group.capacity + 1) if number not in occupied]
    if len(free) < quantity:
        raise ValidationError("Los cupos disponibles no coinciden con el historial. Contacta a un administrador.")
    record = Redemption.objects.create(group=group, service=service, quantity=quantity, request_id=request_id, operator=operator)
    ServiceSlot.objects.bulk_create([
        ServiceSlot(group=group, service=service, number=number, redemption=record)
        for number in free[:quantity]
    ])
    return record, True


@transaction.atomic
def void_redemption(record_id, *, operator, reason):
    if not operator.is_active or not operator.is_staff:
        raise PermissionDenied
    reason = reason.strip()
    if not reason or len(reason) > 300:
        raise ValidationError("Escribe un motivo de hasta 300 caracteres.")
    record = Redemption.objects.select_related("group__event").get(pk=record_id)
    if record.voided_at:
        return False
    if record.service == Service.ENTRY:
        totals = counts(record.group)
        remaining = totals[Service.ENTRY] - record.quantity
        dependent = event_services(record.group.event, enabled_only=False).filter(requires_entry=True)
        blocked = [item.definition.name for item in dependent if totals.get(item.definition.code, 0) > remaining]
        if blocked:
            raise ValidationError("Anula primero las entregas que quedarían sin ingreso: " + ", ".join(blocked) + ".")
    now = timezone.now()
    ServiceSlot.objects.filter(redemption=record, released_at__isnull=True).update(released_at=now)
    record.voided_at, record.voided_by, record.void_reason = now, operator, reason
    record.save(update_fields=["voided_at", "voided_by", "void_reason"])
    return True
