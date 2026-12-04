import control.models
from django.db import migrations, models


def populate_codes(apps, schema_editor):
    Event = apps.get_model("control", "Event")
    for event in Event.objects.using(schema_editor.connection.alias).all():
        event.code = f"EVT-{event.pk:08d}"
        event.save(update_fields=["code"], using=schema_editor.connection.alias)


class Migration(migrations.Migration):
    dependencies = [("control", "0002_personnel_master")]
    operations = [
        migrations.AddField(model_name="event", name="code", field=models.CharField(max_length=20, null=True, editable=False, verbose_name="código")),
        migrations.RunPython(populate_codes, migrations.RunPython.noop),
        migrations.AlterField(model_name="event", name="code", field=models.CharField(default=control.models.event_code, max_length=20, unique=True, editable=False, verbose_name="código")),
    ]
