from datetime import date
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from control.importer import import_workbook
from control.models import Event


class Command(BaseCommand):
    help = "Asocia asistentes a un evento por código, o crea uno indicando nombre y fecha."

    def add_arguments(self, parser):
        parser.add_argument("file")
        parser.add_argument("--event-code")
        parser.add_argument("--name")
        parser.add_argument("--date", type=date.fromisoformat)

    def handle(self, *args, **options):
        try:
            if options["event_code"]:
                if options["name"] or options["date"]:
                    raise CommandError("Usa --event-code o --name y --date, sin combinarlos.")
                selected = Event.objects.filter(code=options["event_code"].strip().upper()).first()
                if not selected:
                    raise CommandError("El código de evento no existe.")
                event, report = import_workbook(options["file"], event_id=selected.pk)
            else:
                event, report = import_workbook(options["file"], event_name=options["name"], event_date=options["date"])
        except (ValidationError, OSError) as exc:
            raise CommandError(str(exc))
        self.stdout.write(self.style.SUCCESS(f"Evento {event.code} (id {event.id}): {report}"))
