"""
Exportador de resultados a Excel.

Columnas: Nombre de publicación | Link | Ubicación | Puesto | Salario |
Plataforma | Estado | Fecha

- El Link se guarda como hyperlink clickeable.
- Si el archivo ya existe, agrega filas nuevas al final (no lo pisa) y evita
  duplicados por Link.
"""

from pathlib import Path
from datetime import datetime
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter

COLUMNS = [
    "Nombre de publicación", "Link", "Ubicación", "Puesto",
    "Salario", "Plataforma", "Estado", "Fecha",
]

HEADER_FILL = PatternFill(start_color="C6A9DE", end_color="C6A9DE", fill_type="solid")
HEADER_FONT = Font(bold=True, color="1E1E1E")
LINK_FONT = Font(color="0563C1", underline="single")


def _init_workbook(path: Path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Postulaciones"
    for i, col in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=i, value=col)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")
    widths = [40, 45, 22, 30, 18, 14, 20, 14]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    return wb, ws


def export_jobs(jobs: list, estado_default: str, excel_path: str):
    """
    jobs: lista de JobListing (o dict con las claves de to_row())
    estado_default: "Aplicado" / "Requiere revisión manual" / etc, si no viene
                     por item.
    """
    path = Path(excel_path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Chequeo real de que la carpeta quedó accesible (mkdir no siempre
        # falla si la unidad no existe, según el sistema).
        if not path.parent.exists():
            raise OSError(f"No se pudo acceder a la carpeta {path.parent}")
    except OSError as e:
        fallback_path = Path("output") / "postulaciones_backup.xlsx"
        fallback_path.parent.mkdir(parents=True, exist_ok=True)
        print(f"⚠️  No se pudo acceder a {path} ({e}). "
              f"¿Olvidaste iniciar Google Drive? Guardando backup local en {fallback_path}")
        path = fallback_path

    if path.exists():
        wb = openpyxl.load_workbook(path)
        ws = wb["Postulaciones"] if "Postulaciones" in wb.sheetnames else wb.active
        # Mapa link -> número de fila, para poder actualizar filas existentes
        # en vez de solo detectarlas y saltarlas (si no, un reintento que
        # ahora sí logra aplicar nunca se reflejaría en el Excel).
        fila_por_link = {
            ws.cell(row=r, column=2).value: r
            for r in range(2, ws.max_row + 1)
            if ws.cell(row=r, column=2).value
        }
    else:
        wb, ws = _init_workbook(path)
        fila_por_link = {}

    next_row = ws.max_row + 1
    added = 0
    updated = 0

    for job in jobs:
        row_data = job.to_row() if hasattr(job, "to_row") else job
        link = row_data.get("Link", "")

        estado = row_data.get("Estado", estado_default)
        fecha = row_data.get("Fecha", datetime.now().strftime("%Y-%m-%d %H:%M"))

        values = [
            row_data.get("Nombre de publicación", ""),
            link,
            row_data.get("Ubicación", ""),
            row_data.get("Puesto", ""),
            row_data.get("Salario", ""),
            row_data.get("Plataforma", ""),
            estado,
            fecha,
        ]

        if link in fila_por_link:
            # Ya existe: solo actualizamos Estado y Fecha (columnas 7 y 8),
            # sin tocar el resto por si el usuario editó algo a mano.
            fila_existente = fila_por_link[link]
            estado_actual = ws.cell(row=fila_existente, column=7).value
            if estado_actual != estado:
                ws.cell(row=fila_existente, column=7, value=estado)
                ws.cell(row=fila_existente, column=8, value=fecha)
                updated += 1
            continue

        for col_idx, val in enumerate(values, start=1):
            cell = ws.cell(row=next_row, column=col_idx, value=val)
            if col_idx == 2 and val:  # columna Link
                cell.hyperlink = val
                cell.font = LINK_FONT

        fila_por_link[link] = next_row
        next_row += 1
        added += 1

    try:
        wb.save(path)
    except OSError as e:
        fallback_path = Path("output") / "postulaciones_backup.xlsx"
        fallback_path.parent.mkdir(parents=True, exist_ok=True)
        print(f"⚠️  No se pudo guardar en {path} ({e}). Guardando backup local en {fallback_path}")
        wb.save(fallback_path)
        path = fallback_path

    print(f"Excel actualizado: {path} ({added} filas nuevas, {updated} filas actualizadas)")
    return path


if __name__ == "__main__":
    # Prueba rápida con datos de ejemplo
    from scrapers.base import JobListing

    ejemplo = [
        JobListing(
            titulo_publicacion="Pentester Semi Senior - Empresa X",
            link="https://www.computrabajo.com.ar/oferta-ejemplo-123",
            ubicacion="La Plata, Buenos Aires",
            puesto="Pentester Semi Senior",
            plataforma="Computrabajo",
            salario="$1.800.000 - $2.200.000",
        ),
        JobListing(
            titulo_publicacion="Analista de Ciberseguridad - Empresa Y",
            link="https://www.linkedin.com/jobs/view/ejemplo-456",
            ubicacion="Remoto",
            puesto="Analista de Ciberseguridad",
            plataforma="LinkedIn",
            salario=None,
        ),
    ]
    export_jobs(ejemplo, estado_default="Requiere revisión manual", excel_path="output/postulaciones.xlsx")
