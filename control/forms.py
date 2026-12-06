from django import forms
from .models import Event, FamilyGroup, Personnel, Sector, ServiceDefinition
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


def validate_xlsx(file):
    if not file.name.lower().endswith(".xlsx") or file.size > 5 * 1024 * 1024:
        raise forms.ValidationError("Selecciona un XLSX de hasta 5 MB.")


class ImportForm(forms.Form):
    event = forms.ModelChoiceField(label="Evento de destino", queryset=Event.objects.all(), empty_label="Selecciona un evento")
    file = forms.FileField(label="Planilla de asistentes (.xlsx)", validators=[validate_xlsx])


class PersonnelImportForm(forms.Form):
    file = forms.FileField(label="Planilla de personal (.xlsx)", validators=[validate_xlsx])


class ServiceDefinitionForm(forms.ModelForm):
    class Meta:
        model = ServiceDefinition
        fields = ["code", "name", "position", "presentation"]
        help_texts = {"presentation": 'Opcional. Ejemplo: {"icon": "☕", "button_text": "Entregar desayuno"}'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["code"].disabled = bool(self.instance.pk)

    def clean_presentation(self):
        value = self.cleaned_data["presentation"]
        if value is None:
            return {}
        limits = {"icon": 12, "button_text": 60}
        if not isinstance(value, dict) or any(
            key not in limits or not isinstance(text, str) or len(text) > limits[key]
            for key, text in value.items()
        ):
            raise forms.ValidationError("Usa un objeto JSON con icon y button_text opcionales, ambos textos.")
        return value


class EventServicesForm(forms.Form):
    enabled = forms.ModelMultipleChoiceField(
        label="Servicios habilitados", queryset=ServiceDefinition.objects.all(),
        widget=forms.CheckboxSelectMultiple, required=False,
    )
    requires_entry = forms.ModelMultipleChoiceField(
        label="Servicios que requieren ingreso previo", queryset=ServiceDefinition.objects.exclude(code="entry"),
        widget=forms.CheckboxSelectMultiple, required=False,
    )

    def clean(self):
        values = super().clean()
        if "enabled" not in values or "requires_entry" not in values:
            return values
        enabled = set(values["enabled"].values_list("code", flat=True))
        requires_entry = set(values["requires_entry"].values_list("code", flat=True))
        if not requires_entry <= enabled or (requires_entry and "entry" not in enabled):
            raise forms.ValidationError("Habilita Ingreso y cada servicio que marques con ingreso previo.")
        return values


class VoidForm(forms.Form):
    reason = forms.CharField(label="Motivo de anulación", max_length=300, widget=forms.Textarea(attrs={"rows": 3}))
