import sqlite3
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Crea un respaldo consistente con la API de backup de SQLite."
    def add_arguments(self, parser):
        parser.add_argument("destination")

    def handle(self, *args, **options):
        target = Path(options["destination"]).resolve()
        source = Path(settings.DATABASES["default"]["NAME"]).resolve()
        if target == source or target.exists():
            raise CommandError("El destino debe ser nuevo y distinto de la base activa.")
        if not source.exists():
            raise CommandError("La base activa no existe.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(source)) as src, sqlite3.connect(str(target)) as dst:
            src.backup(dst)
            result = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise CommandError("El respaldo no pasó la verificación de integridad.")
        self.stdout.write(self.style.SUCCESS(f"Respaldo verificado: {target}"))
