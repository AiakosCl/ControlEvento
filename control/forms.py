from django import forms
from .models import Event, FamilyGroup, Personnel, Sector
from .services import counts
from .rut import normalize_rut


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ["name", "date"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


class PersonnelForm(forms.ModelForm):
    class Meta:
        model = Personnel
        fields = ["rut", "name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.registrations.exists():
            self.fields["rut"].disabled = True
            self.fields["rut"].help_text = "El RUT está vinculado a inscripciones y no se puede cambiar."
        self.fields["name"].help_text = "Actualiza el maestro. Las inscripciones anteriores conservan el nombre de su importación."

    def clean_rut(self):
        return normalize_rut(self.cleaned_data["rut"])

    def clean_name(self):
        value = self.cleaned_data["name"].strip()
        if not value:
            raise forms.ValidationError("Escribe el nombre de la persona.")
        return value


class AttendeeForm(forms.ModelForm):
    class Meta:
        model = FamilyGroup
        fields = ["person", "sector", "capacity"]
        labels = {"person": "Trabajador del maestro", "sector": "Sector de trabajo", "capacity": "Cupos del grupo (incluye al trabajador)"}
        widgets = {"capacity": forms.NumberInput(attrs={"min": 1, "max": 1000, "inputmode": "numeric"})}

    def __init__(self, *args, event, **kwargs):
        super().__init__(*args, **kwargs)
        self.event = event
        self.instance.event = event
        self.fields["person"].queryset = Personnel.objects.order_by("name", "rut")
        self.fields["sector"].queryset = Sector.objects.order_by("name")
        if self.instance.pk and self.instance.redemptions.exists():
            for field in ("person", "sector"):
                self.fields[field].disabled = True
                self.fields[field].help_text = "No se cambia después de registrar servicios, para conservar el historial."

    def clean_capacity(self):
        quantity = self.cleaned_data["capacity"]
        if not 1 <= quantity <= 1000:
            raise forms.ValidationError("Indica entre 1 y 1000 cupos.")
        if self.instance.pk:
            used = max(counts(self.instance).values())
            if quantity < used:
                raise forms.ValidationError(f"Ya hay {used} cupos registrados. No puedes reducir el grupo por debajo de esa cantidad.")
        return quantity

    def clean_person(self):
        person = self.cleaned_data["person"]
        if FamilyGroup.objects.filter(event=self.event, person=person).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Este trabajador ya está inscrito en el evento.")
        return person


class ImportForm(forms.Form):
    event = forms.ModelChoiceField(label="Evento de destino", queryset=Event.objects.all(), empty_label="Selecciona un evento")
    file = forms.FileField(label="Planilla BaseAsistentes (.xlsx)")

    def clean_event(self):
        event = self.cleaned_data["event"]
        if event.familygroup_set.exists():
            raise forms.ValidationError("Este evento ya tiene asistentes. Crea otro evento para cargar una lista nueva.")
        return event

    def clean_file(self):
        file = self.cleaned_data["file"]
        if not file.name.lower().endswith(".xlsx") or file.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Selecciona un XLSX de hasta 5 MB.")
        return file
