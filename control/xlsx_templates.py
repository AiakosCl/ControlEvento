from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .bulk import ATTENDEE_HEADERS, PERSONNEL_HEADERS, SECTOR_HEADERS
from .models import Sector


def template_file(kind):
    book = Workbook()
    sheet = book.active
    if kind == "personal":
        sheet.title = "Maestro"
        format_sheet(sheet, PERSONNEL_HEADERS, (22, 56), text_columns="AB")
        instructions = [
            "Completa la hoja Maestro desde la fila 2. Mantén los encabezados.",
            "PersonaID: RUT con dígito verificador, por ejemplo 12.345.678-5.",
            "Nombre: nombre completo, hasta 200 caracteres.",
            "Si el RUT ya existe, se actualiza el nombre en el maestro.",
        ]
    else:
        sheet.title = "Asistentes"
        format_sheet(sheet, ATTENDEE_HEADERS, (24, 22, 18), text_columns="AB")
        validation = DataValidation(type="whole", operator="between", formula1=1, formula2=1000,
                                    allow_blank=True, showErrorMessage=True)
        validation.error = "Escribe un entero entre 1 y 1000."
        sheet.add_data_validation(validation)
        validation.add("C2:C20000")
        sectors = book.create_sheet("Sectores")
        format_sheet(sectors, SECTOR_HEADERS, (24, 52), text_columns="AB")
        for key, name in Sector.objects.order_by("name", "code").values_list("code", "name"):
            sectors.append([key, name])
            for cell in sectors[sectors.max_row]:
                cell.data_type = "s"
        instructions = [
            "Completa Asistentes desde la fila 2, con una fila por grupo familiar.",
            "AreaID: copia el código de Sectores. Si falta, agrégalo en esa hoja.",
            "PersonaID: RUT del trabajador, previamente cargado en el maestro.",
            "Asistentes: total del grupo, incluido el trabajador. Usa un entero entre 1 y 1000.",
            "Sube el archivo desde Cargar lista y selecciona el evento de destino.",
        ]
    guide = book.create_sheet("Instrucciones")
    format_sheet(guide, ["Cómo completar y cargar la plantilla"], (100,))
    for instruction in instructions:
        guide.append([instruction])
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output


def format_sheet(sheet, headers, widths, text_columns=""):
    sheet.append(headers)
    sheet.freeze_panes = "A2"
    for cell, width in zip(sheet[1], widths):
        sheet.column_dimensions[cell.column_letter].width = width
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="174F43")
    for column in text_columns:
        sheet.column_dimensions[column].number_format = "@"
