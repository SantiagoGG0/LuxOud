import mimetypes
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Optional

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import HttpResponseNotAllowed
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.text import slugify

from openpyxl import load_workbook, Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

from .excel_export import HEADER_BOTTOM_BORDER, HEADER_FILL, HEADER_FONT, TITLE_FONT, workbook_response

MAX_IMAGE_DOWNLOAD_BYTES = 8 * 1024 * 1024
IMAGE_DOWNLOAD_TIMEOUT = 8


class InvalidWorkbookError(Exception):
    """El archivo subido no es un .xlsx legible."""


@dataclass
class ImportColumn:
    """Describe una columna de la plantilla de importación: `key` identifica
    la columna en el código (no en la hoja — el orden de columnas es fijo,
    generado por nosotros), `label` es lo que ve el usuario en el
    encabezado, `required`/`help_text` alimentan el encabezado y el
    comentario de ayuda de la celda."""

    key: str
    label: str
    required: bool = False
    help_text: str = ""


@dataclass
class RowResult:
    """Resultado de validar (sin guardar) una fila de la plantilla subida."""

    row_number: int
    natural_key: str
    action: Optional[str] = None  # "create" | "update"
    cleaned: Optional[dict] = None
    errors: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.errors and self.cleaned is not None


TRUE_VALUES = {"si", "sí", "s", "true", "verdadero", "1", "x", "yes"}
FALSE_VALUES = {"no", "n", "false", "falso", "0", ""}


def parse_bool(value, default=False):
    """Interpreta valores típicos de una celda de Excel como booleano
    ('Sí'/'No', 'true'/'false', 1/0, vacío) — nunca lanza, cae al valor
    por defecto ante cualquier cosa que no reconozca."""
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    return default


def match_choice(value, choices):
    """Empareja el valor de una celda contra una lista de choices de Django
    ([(key, label), ...]), aceptando tanto la clave interna ('masculino')
    como la etiqueta visible ('Masculino'), sin importar mayúsculas.
    Devuelve la clave interna, o None si no hay coincidencia."""
    if value in (None, ""):
        return None
    text = str(value).strip().lower()
    for key, label in choices:
        if text == str(key).lower() or text == str(label).lower():
            return key
    return None


def download_image(url):
    """Descarga una imagen desde un enlace http(s) para adjuntarla a un
    ImageField. Nunca lanza: devuelve None si algo falla (enlace roto, no
    es una imagen, muy pesada, se demora demasiado) para que el resto de
    la fila se pueda seguir importando sin esa foto."""
    if not url:
        return None
    url = str(url).strip()
    if not url.lower().startswith(("http://", "https://")):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "LuxOudImport/1.0"})
        with urllib.request.urlopen(req, timeout=IMAGE_DOWNLOAD_TIMEOUT) as response:
            content_type = (response.headers.get("Content-Type") or "").split(";")[0].strip()
            if content_type and not content_type.startswith("image/"):
                return None
            data = response.read(MAX_IMAGE_DOWNLOAD_BYTES + 1)
            if len(data) > MAX_IMAGE_DOWNLOAD_BYTES or not data:
                return None
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, OSError):
        return None

    ext = mimetypes.guess_extension(content_type) if content_type else None
    if not ext:
        guessed_name = url.split("?")[0].rsplit("/", 1)[-1]
        ext = "." + guessed_name.rsplit(".", 1)[-1] if "." in guessed_name else ".jpg"
    base = slugify(url.split("?")[0].rsplit("/", 1)[-1].rsplit(".", 1)[0]) or "importada"
    return ContentFile(data, name=f"{base}{ext}")


def build_template_workbook(columns, title, help_sheets=None):
    """Genera la plantilla descargable: hoja 1 con los encabezados (uno por
    `ImportColumn`, con comentario de ayuda si trae `help_text`), hoja
    "Ayuda" opcional con los nombres válidos ya cargados en el sistema
    (marcas, notas, familias olfativas, bodegas) para que la persona sepa
    qué valores puede usar sin adivinar."""
    wb = Workbook()
    ws = wb.active
    ws.title = (title or "Plantilla")[:31]
    ws.sheet_view.showGridLines = False

    last_col_letter = get_column_letter(max(len(columns), 1))
    ws.merge_cells(f"A1:{last_col_letter}1")
    banner = ws["A1"]
    banner.value = f"Plantilla — {title}"
    banner.font = TITLE_FONT
    banner.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26

    header_row = 2
    for col_idx, column in enumerate(columns, start=1):
        label = column.label + (" *" if column.required else "")
        cell = ws.cell(row=header_row, column=col_idx, value=label)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = HEADER_BOTTOM_BORDER
        if column.help_text:
            cell.comment = Comment(column.help_text, "LuxOud")
        ws.column_dimensions[get_column_letter(col_idx)].width = max(len(column.label) + 4, 14)
    ws.row_dimensions[header_row].height = 34
    ws.freeze_panes = f"A{header_row + 1}"

    if help_sheets:
        help_ws = wb.create_sheet("Ayuda")
        help_ws.sheet_view.showGridLines = False
        for col_idx, (heading, values) in enumerate(help_sheets.items(), start=1):
            values = list(values)
            cell = help_ws.cell(row=1, column=col_idx, value=heading)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            for row_idx, value in enumerate(values, start=2):
                help_ws.cell(row=row_idx, column=col_idx, value=value)
            help_ws.column_dimensions[get_column_letter(col_idx)].width = max(len(heading) + 4, 18)

    return wb


def read_uploaded_workbook(uploaded_file):
    """Lee el archivo subido y devuelve la lista de filas de datos (sin la
    fila de banner ni la de encabezados, sin filas completamente vacías).
    Nunca deja pasar una excepción cruda de openpyxl — la traduce a
    `InvalidWorkbookError` para que la vista pueda mostrar un mensaje
    amigable en vez de una página de error."""
    try:
        wb = load_workbook(uploaded_file, data_only=True, read_only=True)
        ws = wb.active
        rows = []
        for row in ws.iter_rows(min_row=3, values_only=True):
            if row is None or all(cell in (None, "") for cell in row):
                continue
            rows.append(row)
        return rows
    except InvalidWorkbookError:
        raise
    except Exception as exc:
        raise InvalidWorkbookError("El archivo no parece ser un Excel (.xlsx) válido o está dañado.") from exc


class ExcelImportAdminMixin:
    """Sube→previsualiza→confirma una carga masiva desde Excel, simétrico a
    `ExcelExportAdminMixin`. Cada ModelAdmin que lo use define
    `import_title`/`import_columns` y sus propios `import_parse_row`/
    `import_commit_row` — no hay mapeo genérico de columnas a campos
    porque algunos importadores (Fragancias) escriben en varios modelos
    relacionados a la vez, no solo en el modelo principal.

    Las vistas se registran a mano desde el `get_urls()` de cada
    ModelAdmin (mismo patrón que `ProductAdmin.get_urls()` ya usa para
    `product-info/`), envueltas en `self.admin_site.admin_view(...)`.

    `import_parse_row` recibe un `context` — un dict común a todas las
    filas de la misma subida (se crea una vez por archivo, no por fila) —
    para que un importador pueda recordar algo entre filas sin guardar
    estado en `self` (el ModelAdmin se reutiliza entre peticiones, así
    que no es seguro guardar ahí nada específico de una subida). Lo usa
    Fragancias para saber si el nombre de una fila ya apareció antes en
    el mismo archivo (misma fragancia, otro tamaño)."""

    import_title = ""
    import_columns = []

    def import_template_extra_columns(self):
        return []

    def import_help_sheets(self):
        return {}

    def import_parse_row(self, request, row_number, cell_values, context):
        raise NotImplementedError

    def import_commit_row(self, request, cleaned):
        raise NotImplementedError

    def _import_session_key(self):
        return f"excel_import_{self.model._meta.app_label}_{self.model._meta.model_name}"

    def _import_changelist_url(self):
        opts = self.model._meta
        return f"admin:{opts.app_label}_{opts.model_name}_changelist"

    def _import_url_name(self, suffix):
        opts = self.model._meta
        return f"admin:{opts.app_label}_{opts.model_name}_{suffix}"

    def import_template_view(self, request):
        if not self.has_add_permission(request):
            raise PermissionDenied
        columns = list(self.import_columns) + list(self.import_template_extra_columns())
        wb = build_template_workbook(columns, self.import_title, self.import_help_sheets())
        filename = f"plantilla-{slugify(self.import_title)}.xlsx"
        return workbook_response(wb, filename)

    def _import_form_context(self, request, error=None):
        opts = self.model._meta
        return {
            **self.admin_site.each_context(request),
            "title": f"Importar {self.import_title} desde Excel",
            "opts": opts,
            "import_title": self.import_title,
            "template_download_url": reverse(self._import_url_name("import_template")),
            "error": error,
        }

    def import_upload_view(self, request):
        if not self.has_add_permission(request):
            raise PermissionDenied
        opts = self.model._meta

        if request.method == "POST":
            uploaded = request.FILES.get("file")
            if not uploaded:
                context = self._import_form_context(request, error="Selecciona un archivo .xlsx para subir.")
                return TemplateResponse(request, "admin/excel_import_form.html", context)

            try:
                rows = read_uploaded_workbook(uploaded)
            except InvalidWorkbookError as exc:
                context = self._import_form_context(request, error=str(exc))
                return TemplateResponse(request, "admin/excel_import_form.html", context)

            context = {}
            results = [self.import_parse_row(request, i, cell_values, context) for i, cell_values in enumerate(rows, start=3)]

            request.session[self._import_session_key()] = [
                {
                    "row_number": r.row_number,
                    "natural_key": r.natural_key,
                    "action": r.action,
                    "cleaned": r.cleaned,
                    "errors": r.errors,
                }
                for r in results
            ]

            context = {
                **self.admin_site.each_context(request),
                "title": f"Previsualizar importación — {self.import_title}",
                "opts": opts,
                "import_title": self.import_title,
                "confirm_url": reverse(self._import_url_name("import_confirm")),
                "results": results,
                "created_count": sum(1 for r in results if r.ok and r.action == "create"),
                "updated_count": sum(1 for r in results if r.ok and r.action == "update"),
                "error_count": sum(1 for r in results if not r.ok),
                "total_count": len(results),
            }
            return TemplateResponse(request, "admin/excel_import_preview.html", context)

        return TemplateResponse(request, "admin/excel_import_form.html", self._import_form_context(request))

    def import_confirm_view(self, request):
        if not self.has_add_permission(request):
            raise PermissionDenied
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])

        key = self._import_session_key()
        stored = request.session.get(key)
        if not stored:
            self.message_user(request, "La importación expiró o ya se confirmó antes. Vuelve a subir el archivo.", level=messages.WARNING)
            return redirect(self._import_changelist_url())

        created, updated, failed, warned = 0, 0, [], []
        with transaction.atomic():
            for row in stored:
                if row["errors"] or not row["cleaned"]:
                    continue
                try:
                    with transaction.atomic():
                        obj, was_created = self.import_commit_row(request, row["cleaned"])
                except Exception as exc:  # una fila que falla al confirmar no debe tumbar las demás
                    failed.append((row["row_number"], row["natural_key"], str(exc)))
                    continue
                if was_created:
                    created += 1
                else:
                    updated += 1
                # Un importador puede dejar avisos "suaves" en el objeto guardado
                # (ej. una foto que no se pudo descargar) que no ameritan tumbar
                # la fila — se muestran aparte de los fallos duros.
                row_warnings = getattr(obj, "_import_warnings", None)
                if row_warnings:
                    warned.append((row["row_number"], row["natural_key"], row_warnings))

        del request.session[key]

        summary = f"Importación completa: {created} creada(s), {updated} actualizada(s)."
        if failed:
            detail = "; ".join(f"fila {n} ({nk}): {err}" for n, nk, err in failed)
            summary += f" {len(failed)} fila(s) fallaron al guardar — {detail}"
        if warned:
            detail = "; ".join(f"fila {n} ({nk}): {', '.join(w)}" for n, nk, w in warned)
            summary += f" {len(warned)} fila(s) con avisos — {detail}"

        self.message_user(request, summary, level=messages.WARNING if (failed or warned) else messages.SUCCESS)

        return redirect(self._import_changelist_url())
