import csv
import uuid
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import ValidationError
from django.db import OperationalError, transaction
from django.db.models import Count, Q, Sum
from django.db.models.deletion import ProtectedError
from django.core.paginator import Paginator
from django.http import FileResponse, HttpResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from .bulk import import_event_list, import_personnel
from .forms import AttendeeForm, EventForm, ImportForm, PersonnelForm, PersonnelImportForm
from .xlsx_templates import template_file
from .models import Event, FamilyGroup, Personnel, Redemption, Service
from .rut import rut_from_input
from .services import counts, redeem


@login_required
@never_cache
def home(request):
    events = Event.objects.all()
    event_id = request.GET.get("event")
    code = request.GET.get("code", "").strip().upper()
    if code:
        selected = Event.objects.filter(code=code).first()
        if selected:
            return redirect(f"/?event={selected.pk}")
        messages.error(request, "No encontramos un evento con ese código.")
    event = get_object_or_404(Event, pk=event_id) if event_id and event_id.isdigit() else events.first()
    sectors, totals = {}, dict(groups=0, capacity=0, included=0, additional=0, entry=0, breakfast=0, lunch=0)
    if event:
        for group in FamilyGroup.objects.filter(event=event).select_related("sector"):
            row = sectors.setdefault(group.sector_id, dict(name=group.sector.name, groups=0, capacity=0, included=0, additional=0, entry=0, breakfast=0, lunch=0))
            row["groups"] += 1
            row["capacity"] += group.capacity
            row["included"] += group.included
            row["additional"] += group.additional
        for row in Redemption.objects.filter(group__event=event).values("group__sector_id", "service").annotate(total=Sum("quantity")).order_by():
            sectors[row["group__sector_id"]][row["service"]] = row["total"]
        for row in sectors.values():
            for key in totals:
                totals[key] += row[key]
    return render(request, "control/home.html", {"events": events, "event": event, "sectors": sectors.values(), "totals": totals})


@login_required
@require_POST
def lookup(request, event_id):
    get_object_or_404(Event, pk=event_id)
    try:
        rut = rut_from_input(request.POST.get("rut", ""))
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect(f"/?event={event_id}")
    group = FamilyGroup.objects.filter(event_id=event_id, rut=rut).first()
    if not group:
        messages.error(request, "RUT válido, pero no está inscrito en esta actividad.")
        return redirect(f"/?event={event_id}")
    return redirect("group", pk=group.pk)


@login_required
@never_cache
def group_detail(request, pk):
    group = get_object_or_404(FamilyGroup.objects.select_related("event", "sector"), pk=pk)
    totals = counts(group)
    services = []
    for service, label in Service.choices:
        available = (group.capacity if service == Service.ENTRY else totals[Service.ENTRY]) - totals[service]
        services.append(dict(key=service, label=label, used=totals[service], remaining=group.capacity - totals[service], available=available, token=uuid.uuid4()))
    return render(request, "control/group.html", {"group": group, "services": services, "history": group.redemptions.select_related("operator")[:30]})


@login_required
@require_POST
def register(request, pk):
    get_object_or_404(FamilyGroup, pk=pk)
    try:
        quantity = int(request.POST.get("quantity", ""))
        request_id = uuid.UUID(request.POST.get("request_id", ""))
        record, created = redeem(group_id=pk, service=request.POST.get("service"), quantity=quantity, request_id=request_id, operator=request.user)
        messages.success(request, f"{record.get_service_display()}: {record.quantity} cupo(s) registrado(s)." if created else "Esta solicitud ya estaba confirmada. No se descontaron cupos nuevamente.")
    except (ValueError, TypeError):
        messages.error(request, "Solicitud inválida. Actualiza la pantalla e intenta nuevamente.")
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    except OperationalError:
        messages.error(request, "No se pudo confirmar. Comprueba el historial antes de reintentar.")
    return redirect("group", pk=pk)


@login_required
@user_passes_test(lambda user: user.is_staff)
@never_cache
def import_sheet(request):
    form = ImportForm(request.POST or None, request.FILES or None, initial={"event": request.GET.get("event")})
    if request.method == "POST" and form.is_valid():
        try:
            event, report = import_event_list(form.cleaned_data["file"], event_id=form.cleaned_data["event"].pk)
            summary = f'{report["groups"]} grupos, {report["capacity"]} cupos y {report["additional"]} adicionales.'
            if "personnel" in report:
                summary += f' Maestros cargados: {report["personnel"]} personas y {report["sectors"]} áreas.'
            elif report["new_sectors"]:
                summary += f' Sectores nuevos: {report["new_sectors"]}.'
            messages.success(request, f"Importación completa. {summary}")
            return redirect(f"/?event={event.id}")
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(request, "control/import.html", {"form": form})


@login_required
@user_passes_test(lambda user: user.is_staff)
@never_cache
def personnel_import(request):
    form = PersonnelImportForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            created, updated, unchanged = import_personnel(form.cleaned_data["file"])
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, f"Maestro cargado. {created} altas, {updated} nombres actualizados y {unchanged} sin cambios.")
            return redirect("personnel")
    return render(request, "control/personnel_import.html", {"form": form})


@login_required
@user_passes_test(lambda user: user.is_staff)
@never_cache
def download_import_template(request, kind):
    if kind not in ("personal", "asistentes"):
        raise Http404
    return FileResponse(template_file(kind), as_attachment=True, filename=f"Plantilla-{kind}.xlsx")


def csv_safe(value):
    text = str(value)
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


@login_required
@never_cache
def export_csv(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="actividad-{event.id}.csv"'
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["Sector", "RUT", "Trabajador", "Inscritos", "Incluidos", "Adicionales", "Ingresos", "Desayunos", "Almuerzos"])
    for group in FamilyGroup.objects.filter(event=event).select_related("sector").order_by("sector__name", "name"):
        used = counts(group)
        writer.writerow([csv_safe(group.sector.name), group.rut, csv_safe(group.name), group.capacity, group.included, group.additional, *[used[s] for s in Service.values]])
    return response


@login_required
@user_passes_test(lambda user: user.is_staff)
@never_cache
def event_create(request):
    form = EventForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        event = form.save()
        messages.success(request, f"Evento creado. Código: {event.code}. Ahora puedes asociar su lista de asistentes.")
        return redirect(f"/importar/?event={event.pk}")
    return render(request, "control/event_form.html", {"form": form})


@login_required
@never_cache
def attendees(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    query = request.GET.get("q", "").strip()
    groups = FamilyGroup.objects.filter(event=event).select_related("sector", "person").order_by("name", "id")
    if query:
        normalized = query.replace(".", "").upper()
        groups = groups.filter(Q(name__icontains=query) | Q(rut__icontains=normalized))
    page = Paginator(groups, 30).get_page(request.GET.get("page"))
    return render(request, "control/attendees.html", {"event": event, "page": page, "query": query})


@login_required
@user_passes_test(lambda user: user.is_staff)
@never_cache
def personnel_list(request):
    query = request.GET.get("q", "").strip()
    people = Personnel.objects.annotate(registration_count=Count("registrations"))
    if query:
        people = people.filter(Q(name__icontains=query) | Q(rut__icontains=query.replace(".", "").upper()))
    page = Paginator(people.order_by("name", "id"), 30).get_page(request.GET.get("page"))
    return render(request, "control/personnel_list.html", {"page": page, "query": query})


@login_required
@user_passes_test(lambda user: user.is_staff)
@never_cache
@transaction.atomic
def personnel_edit(request, pk=None):
    person = get_object_or_404(Personnel, pk=pk) if pk else None
    form = PersonnelForm(request.POST or None, instance=person)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Persona guardada en el maestro.")
        return redirect("personnel")
    return render(request, "control/personnel_form.html", {"form": form, "person": person})


@login_required
@user_passes_test(lambda user: user.is_staff)
@never_cache
@transaction.atomic
def personnel_delete(request, pk):
    person = get_object_or_404(Personnel, pk=pk)
    registrations = person.registrations.select_related("event").all()
    if request.method == "POST":
        try:
            person.delete()
        except ProtectedError:
            messages.error(request, "No se puede eliminar una persona vinculada a eventos. Su historial debe conservarse.")
        else:
            messages.success(request, "Persona eliminada del maestro.")
        return redirect("personnel")
    return render(request, "control/personnel_delete.html", {"person": person, "registrations": registrations})


@login_required
@user_passes_test(lambda user: user.is_staff)
@never_cache
@transaction.atomic
def attendee_edit(request, event_id, pk=None):
    event = get_object_or_404(Event, pk=event_id)
    group = get_object_or_404(FamilyGroup, pk=pk, event=event) if pk else None
    form = AttendeeForm(request.POST or None, instance=group, event=event)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.event = event
        if group is None or not saved.redemptions.exists():
            saved.rut, saved.name = saved.person.rut, saved.person.name
        saved.save()
        messages.success(request, "Inscripción guardada. Los cupos del evento fueron actualizados.")
        return redirect("attendees", event_id=event.pk)
    return render(request, "control/attendee_form.html", {"form": form, "event": event, "group": group})


@login_required
@user_passes_test(lambda user: user.is_staff)
@never_cache
@transaction.atomic
def attendee_delete(request, event_id, pk):
    event = get_object_or_404(Event, pk=event_id)
    group = get_object_or_404(FamilyGroup, event=event, pk=pk)
    has_records = group.redemptions.exists()
    if request.method == "POST":
        try:
            group.delete()
        except ProtectedError:
            messages.error(request, "No se puede eliminar una inscripción con ingresos o entregas registrados.")
        else:
            messages.success(request, "Inscripción eliminada del evento. El trabajador sigue en el maestro de personal.")
        return redirect("attendees", event_id=event.pk)
    return render(request, "control/attendee_delete.html", {"event": event, "group": group, "has_records": has_records})


@login_required
@never_cache
def service_station(request, event_id, service):
    if service not in Service.values:
        raise Http404
    event = get_object_or_404(Event, pk=event_id)
    group, used, available = None, {}, 0
    token = uuid.uuid4()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "lookup":
            try:
                rut = rut_from_input(request.POST.get("rut", ""))
                group = FamilyGroup.objects.select_related("sector").filter(event=event, rut=rut).first()
                if group is None:
                    messages.error(request, "El trabajador no está inscrito en este evento. No se registró ningún servicio.")
            except ValidationError as exc:
                messages.error(request, " ".join(exc.messages))
        elif action == "redeem":
            group = get_object_or_404(FamilyGroup.objects.select_related("sector"), pk=request.POST.get("group_id") if str(request.POST.get("group_id", "")).isdigit() else 0, event=event)
            try:
                token = uuid.UUID(request.POST.get("request_id", ""))
                quantity = int(request.POST.get("quantity", ""))
                record, created = redeem(group_id=group.pk, service=service, quantity=quantity, request_id=token, operator=request.user)
                label = dict(Service.choices)[service]
                messages.success(request, f"{label}: {record.quantity} cupo(s) · {group.name}. " + ("Registro confirmado." if created else "La solicitud ya estaba confirmada; no se descontó nuevamente."))
                return redirect(f"/actividad/{event.pk}/servicios/{service}/?scan=1")
            except (ValueError, TypeError):
                messages.error(request, "Solicitud inválida. Escanea nuevamente al trabajador.")
                token = uuid.uuid4()
            except ValidationError as exc:
                messages.error(request, " ".join(exc.messages))
            except OperationalError:
                messages.error(request, "No se pudo confirmar. Revisa los últimos registros antes de reintentar.")
        else:
            messages.error(request, "Acción no reconocida.")
    if group:
        used = counts(group)
        available = (group.capacity if service == Service.ENTRY else used[Service.ENTRY]) - used[service]
    capacity = event.familygroup_set.aggregate(total=Sum("capacity"))["total"] or 0
    completed = Redemption.objects.filter(group__event=event, service=service).aggregate(total=Sum("quantity"))["total"] or 0
    recent = Redemption.objects.filter(group__event=event, service=service).select_related("group", "operator")[:20]
    return render(request, "control/service_station.html", {
        "event": event, "service": service, "label": dict(Service.choices)[service], "is_entry": service == Service.ENTRY,
        "group": group, "used": used, "group_used": used.get(service, 0), "available": available,
        "group_pending": group.capacity - used.get(service, 0) if group else 0,
        "capacity": capacity, "completed": completed, "pending": capacity - completed,
        "token": token, "recent": recent, "autostart": request.GET.get("scan") == "1" and group is None,
    })


def health(request):
    return HttpResponse("ok", content_type="text/plain")
