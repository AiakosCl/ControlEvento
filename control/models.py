import uuid
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


def event_code():
    return "EVT-" + uuid.uuid4().hex[:12].upper()


class Event(models.Model):
    code = models.CharField("código", max_length=20, unique=True, default=event_code, editable=False)
    name = models.CharField("nombre", max_length=160)
    date = models.DateField("fecha")

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = "actividad"
        verbose_name_plural = "actividades"

    def __str__(self):
        return f"{self.code} · {self.name}"


class Sector(models.Model):
    code = models.CharField("código", max_length=100, unique=True)
    name = models.CharField("nombre", max_length=160)

    class Meta:
        verbose_name = "área de trabajo"
        verbose_name_plural = "maestro de áreas"

    def __str__(self):
        return self.name


class Personnel(models.Model):
    rut = models.CharField("RUT", max_length=12, unique=True)
    name = models.CharField("nombre", max_length=200)

    class Meta:
        ordering = ["name", "rut"]
        verbose_name = "persona"
        verbose_name_plural = "maestro de personal"

    def __str__(self):
        return f"{self.name} · {self.rut}"


class FamilyGroup(models.Model):
    event = models.ForeignKey(Event, on_delete=models.PROTECT)
    sector = models.ForeignKey(Sector, on_delete=models.PROTECT)
    person = models.ForeignKey(Personnel, on_delete=models.PROTECT, related_name="registrations", verbose_name="persona del maestro")
    # Copia histórica de la identificación usada al importar esta actividad.
    rut = models.CharField("RUT trabajador", max_length=12)
    name = models.CharField("trabajador", max_length=200)
    capacity = models.PositiveIntegerField("cupos inscritos", validators=[MinValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "person"], name="unique_person_event"),
            models.UniqueConstraint(fields=["event", "rut"], name="unique_worker_event"),
            models.CheckConstraint(condition=models.Q(capacity__gte=1), name="positive_capacity"),
        ]

    @property
    def included(self):
        return min(self.capacity, 2)

    @property
    def additional(self):
        return max(self.capacity - 2, 0)

    def __str__(self):
        return f"{self.name} · {self.rut}"


class Service(models.TextChoices):
    ENTRY = "entry", "Ingreso"
    BREAKFAST = "breakfast", "Desayuno"
    LUNCH = "lunch", "Almuerzo"


class Redemption(models.Model):
    group = models.ForeignKey(FamilyGroup, on_delete=models.PROTECT, related_name="redemptions")
    service = models.CharField(max_length=12, choices=Service.choices)
    quantity = models.PositiveIntegerField()
    request_id = models.UUIDField(unique=True, editable=False)
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gte=1), name="positive_quantity"),
            models.CheckConstraint(condition=models.Q(service__in=["entry", "breakfast", "lunch"]), name="valid_service"),
        ]


class ServiceSlot(models.Model):
    """Un cupo numerado por grupo y servicio, protegido por unicidad."""
    group = models.ForeignKey(FamilyGroup, on_delete=models.PROTECT)
    service = models.CharField(max_length=12, choices=Service.choices)
    number = models.PositiveIntegerField()
    redemption = models.ForeignKey(Redemption, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "service", "number"], name="unique_service_slot"),
            models.CheckConstraint(condition=models.Q(number__gte=1), name="positive_slot"),
        ]
