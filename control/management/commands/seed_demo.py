from datetime import date
from django.core.management.base import BaseCommand
from control.models import Event, FamilyGroup, Personnel, Sector


class Command(BaseCommand):
    help = "Crea una actividad ficticia de demostración sin credenciales predeterminadas."

    def handle(self, *args, **options):
        event, created = Event.objects.get_or_create(name="Demostración · datos ficticios", date=date(2026, 12, 4))
        if not created:
            self.stdout.write("La demostración ya existe.")
            return
        for code, name in [("DEMO-N", "Sector Norte"), ("DEMO-S", "Sector Sur")]:
            sector, _ = Sector.objects.get_or_create(code=code, defaults={"name": name})
            for rut, person, capacity in ([("12345678-5", "Familia de prueba A", 4), ("11111111-1", "Familia de prueba B", 2)] if code == "DEMO-N" else [("22222222-2", "Familia de prueba C", 1)]):
                worker, _ = Personnel.objects.get_or_create(rut=rut, defaults={"name": person})
                FamilyGroup.objects.create(event=event, sector=sector, person=worker, rut=rut, name=person, capacity=capacity)
        self.stdout.write(self.style.SUCCESS("Demostración creada. Prueba con RUT 12.345.678-5."))
