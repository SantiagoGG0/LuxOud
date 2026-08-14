import io
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

from django.contrib import admin
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.http import HttpResponse
from django.template.response import TemplateResponse
from django.utils.text import slugify

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill(start_color="2F2A24", end_color="2F2A24", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
TITLE_FONT = Font(color="2F2A24", bold=True, size=14)
ZEBRA_FILL = PatternFill(start_color="F4F1EC", end_color="F4F1EC", fill_type="solid")
TOTALS_FONT = Font(bold=True)
HEADER_BOTTOM_BORDER = Border(bottom=Side(style="thin", color="D8D2C4"))


@dataclass
class ExcelColumn:
    """Describe una columna exportable: `key` identifica el checkbox en la
    página intermedia, `getter(obj)` produce el valor de la celda."""

    key: str
    label: str
    getter: Callable
    number_format: Optional[str] = None
    totals: bool = False


def build_workbook(rows, columns, title):
    wb = Workbook()
    ws = wb.active
    ws.title = (title or "Datos")[:31]
    ws.sheet_view.showGridLines = False

    last_col_letter = get_column_letter(len(columns))

    ws.merge_cells(f"A1:{last_col_letter}1")
    banner = ws["A1"]
    banner.value = f"{title} — exportado {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    banner.font = TITLE_FONT
    banner.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26

    header_row = 3
    for col_idx, column in enumerate(columns, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=column.label)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = HEADER_BOTTOM_BORDER
    ws.row_dimensions[header_row].height = 22

    widths = [len(column.label) + 2 for column in columns]

    row_idx = header_row
    for row_idx, obj in enumerate(rows, start=header_row + 1):
        for col_idx, column in enumerate(columns, start=1):
            value = column.getter(obj)
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            if column.number_format:
                cell.number_format = column.number_format
            cell.alignment = Alignment(horizontal="right" if column.number_format else "left", vertical="center")
            if (row_idx - header_row) % 2 == 0:
                cell.fill = ZEBRA_FILL
            widths[col_idx - 1] = max(widths[col_idx - 1], len(str(value)) + 2 if value is not None else 0)

    totals_columns = [c for c in columns if c.totals]
    if totals_columns and row_idx > header_row:
        totals_row = row_idx + 1
        ws.cell(row=totals_row, column=1, value="Total").font = TOTALS_FONT
        for col_idx, column in enumerate(columns, start=1):
            if column.totals:
                col_letter = get_column_letter(col_idx)
                cell = ws.cell(row=totals_row, column=col_idx, value=f"=SUM({col_letter}{header_row + 1}:{col_letter}{row_idx})")
                cell.font = TOTALS_FONT
                if column.number_format:
                    cell.number_format = column.number_format

    for col_idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(width, 10), 48)

    ws.freeze_panes = f"A{header_row + 1}"
    ws.auto_filter.ref = f"A{header_row}:{last_col_letter}{max(row_idx, header_row)}"

    return wb


def workbook_response(wb, filename):
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    response = HttpResponse(buffer.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


class ExcelExportAdminMixin:
    """Agrega la acción 'Descargar a Excel' a un ModelAdmin. La subclase
    define `excel_columns` (lista de `ExcelColumn`), `excel_title` y,
    opcionalmente, `excel_row_source(queryset)` cuando las filas a exportar
    no son directamente la queryset del modelo (ej. Traslados exporta sus
    TransferItem).

    Al ejecutarse desde el admin, primero muestra una página intermedia con
    un checkbox por columna — mismo patrón de "acción con confirmación" que
    usa `delete_selected` — y al confirmar genera un único `.xlsx` con solo
    las columnas marcadas."""

    excel_columns = []
    excel_title = ""
    excel_row_source = None

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions["export_excel"] = (self.__class__.export_excel, "export_excel", self.export_excel.short_description)
        return actions

    @admin.action(description="Descargar a Excel")
    def export_excel(self, request, queryset):
        columns_by_key = {c.key: c for c in self.excel_columns}
        title = self.excel_title or str(self.model._meta.verbose_name_plural).title()

        if request.POST.get("apply"):
            selected_keys = request.POST.getlist("columns")
            columns = [columns_by_key[k] for k in selected_keys if k in columns_by_key] or self.excel_columns
            rows = self.excel_row_source(queryset) if self.excel_row_source else queryset
            wb = build_workbook(rows, columns, title)
            filename = f"{slugify(title)}-{datetime.now().strftime('%Y%m%d-%H%M')}.xlsx"
            return workbook_response(wb, filename)

        context = {
            **self.admin_site.each_context(request),
            "title": f"Descargar {title} a Excel",
            "queryset": queryset,
            "columns": self.excel_columns,
            "opts": self.model._meta,
            "action_checkbox_name": ACTION_CHECKBOX_NAME,
        }
        return TemplateResponse(request, "admin/excel_export_form.html", context)
