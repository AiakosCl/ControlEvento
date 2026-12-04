import django.db.models.deletion
from django.db import migrations, models


def populate_personnel(apps, schema_editor):
    Group = apps.get_model("control", "FamilyGroup")
    Personnel = apps.get_model("control", "Personnel")
    alias = schema_editor.connection.alias
    for group in Group.objects.using(alias).select_related("event").order_by("event__date", "event_id", "id"):
        person, _ = Personnel.objects.using(alias).update_or_create(rut=group.rut, defaults={"name": group.name})
        Group.objects.using(alias).filter(pk=group.pk).update(person_id=person.pk)


class Migration(migrations.Migration):
    dependencies = [("control", "0001_initial")]
    operations = [
        migrations.AlterModelOptions(name="sector", options={"verbose_name": "área de trabajo", "verbose_name_plural": "maestro de áreas"}),
        migrations.CreateModel(name="Personnel", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("rut", models.CharField(max_length=12, unique=True, verbose_name="RUT")),
            ("name", models.CharField(max_length=200, verbose_name="nombre")),
        ], options={"ordering": ["name", "rut"], "verbose_name": "persona", "verbose_name_plural": "maestro de personal"}),
        migrations.AddField(model_name="familygroup", name="person", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="registrations", to="control.personnel", verbose_name="persona del maestro")),
        migrations.RunPython(populate_personnel, migrations.RunPython.noop),
        migrations.AlterField(model_name="familygroup", name="person", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="registrations", to="control.personnel", verbose_name="persona del maestro")),
        migrations.AddConstraint(model_name="familygroup", constraint=models.UniqueConstraint(fields=("event", "person"), name="unique_person_event")),
    ]
