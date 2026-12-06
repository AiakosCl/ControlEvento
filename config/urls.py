from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path
from control import pwa, views

urlpatterns = [
    path("manifest.webmanifest", pwa.manifest, name="pwa-manifest"),
    path("service-worker.js", pwa.worker, name="pwa-worker"),
    path("sin-conexion/", pwa.offline, name="pwa-offline"),
    path("admin/", admin.site.urls),
    path("login/", auth.LoginView.as_view(template_name="registration/login.html"), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("", views.home, name="home"),
    path("eventos/nuevo/", views.event_create, name="event-create"),
    path("actividad/<int:event_id>/asistentes/", views.attendees, name="attendees"),
    path("actividad/<int:event_id>/asistentes/nuevo/", views.attendee_edit, name="attendee-create"),
    path("actividad/<int:event_id>/asistentes/<int:pk>/editar/", views.attendee_edit, name="attendee-edit"),
    path("actividad/<int:event_id>/asistentes/<int:pk>/eliminar/", views.attendee_delete, name="attendee-delete"),
    path("actividad/<int:event_id>/servicios/<str:service>/", views.service_station, name="service-station"),
    path("personal/", views.personnel_list, name="personnel"),
    path("personal/nuevo/", views.personnel_edit, name="personnel-create"),
    path("personal/importar/", views.personnel_import, name="personnel-import"),
    path("personal/<int:pk>/editar/", views.personnel_edit, name="personnel-edit"),
    path("personal/<int:pk>/eliminar/", views.personnel_delete, name="personnel-delete"),
    path("actividad/<int:event_id>/buscar/", views.lookup, name="lookup"),
    path("grupo/<int:pk>/", views.group_detail, name="group"),
    path("grupo/<int:pk>/registrar/", views.register, name="register"),
    path("importar/", views.import_sheet, name="import"),
    path("plantillas/<str:kind>/", views.download_import_template, name="import-template"),
    path("actividad/<int:event_id>/exportar/", views.export_csv, name="export"),
    path("servicios/", views.service_catalog, name="service-catalog"),
    path("servicios/<int:pk>/editar/", views.service_catalog, name="service-edit"),
    path("actividad/<int:event_id>/configurar-servicios/", views.configure_event_services, name="event-services"),
    path("registros/<int:pk>/anular/", views.void_record, name="void-record"),
    path("health/", views.health, name="health"),
]
