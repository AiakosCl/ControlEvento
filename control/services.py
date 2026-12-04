from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from .models import FamilyGroup, Redemption, Service, ServiceSlot


def counts(group):
    rows = group.redemptions.values("service").annotate(total=Sum("quantity")).order_by()
    return {service: next((row["total"] for row in rows if row["service"] == service), 0) for service in Service.values}


@transaction.atomic
def redeem(*, group_id, service, quantity, request_id, operator):
    # SQLite IMMEDIATE toma el bloqueo de escritura antes de consultar los cupos.
    group = FamilyGroup.objects.get(pk=group_id)
    previous = Redemption.objects.filter(request_id=request_id).first()
    if previous:
        if (previous.group_id, previous.service, previous.quantity, previous.operator_id) != (group.id, service, quantity, operator.id):
            raise ValidationError("La solicitud ya se usó con otros datos. Actualiza la pantalla.")
        return previous, False
    if service not in Service.values or type(quantity) is not int or quantity < 1:
        raise ValidationError("Selecciona un servicio y una cantidad válida.")
    totals = counts(group)
    limit = group.capacity if service == Service.ENTRY else totals[Service.ENTRY]
    available = limit - totals[service]
    if quantity > available:
        raise ValidationError(f"Solo quedan {available} cupos disponibles para este servicio. Actualiza la pantalla.")
    record = Redemption.objects.create(group=group, service=service, quantity=quantity, request_id=request_id, operator=operator)
    ServiceSlot.objects.bulk_create([
        ServiceSlot(group=group, service=service, number=n, redemption=record)
        for n in range(totals[service] + 1, totals[service] + quantity + 1)
    ])
    return record, True
