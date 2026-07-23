"""
Generador de CV personalizado por vacante.

Toma los datos base del CV (data/cv_base_es.json o cv_base_en.json) más un
"overlay" específico de la vacante (resumen reescrito, orden de habilidades
priorizado, bullets de experiencia re-enfatizados) y produce un PDF con el
mismo diseño del CV original, usando el Chromium de Playwright para
imprimir el HTML a PDF (mismo navegador que ya usa el bot para aplicar,
así no hace falta instalar nada adicional como WeasyPrint/GTK).

Uso:
    python generate_cv.py --lang es --overlay overlays/vacante_123.json --out output/CV_vacante_123.pdf
"""

import json
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_DIR = Path(__file__).parent


def load_json(path):
    p = Path(path)
    if not p.exists():
        example = p.with_suffix(p.suffix + ".example")
        msg = f"No encontré {path}."
        if example.exists():
            msg += (
                f" Parece que todavía no armaste tu CV real: copiá "
                f"{example} a {path} y completá tus datos reales "
                f"(ver README.md, sección 'Puesta en marcha')."
            )
        raise FileNotFoundError(msg)
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def render_experiencia(items):
    html = ""
    for it in items:
        bullets = "".join(f"<li>{b}</li>" for b in it["bullets"])
        html += f"""
        <div class="exp-item">
            <div class="exp-title-line">
                <span>{it['empresa']} | {it['puesto']}</span>
                <span class="date">{it['fecha']}</span>
            </div>
            <ul>{bullets}</ul>
        </div>
        """
    return html


def render_li_list(items):
    return "".join(f"<li>{i}</li>" for i in items)


def render_certs(items):
    return "".join(f"<li><b>{c['nombre']}</b> - {c['institucion']}</li>" for i, c in enumerate(items) for c in [c])


def render_idiomas(items):
    return "".join(f"<li><b>{i['idioma']}</b> - {i['nivel']}</li>" for i in items)


def build_cv(base_data, overlay, lang="es"):
    """Combina datos base con el overlay específico de la vacante."""
    data = json.loads(json.dumps(base_data))  # deep copy

    if overlay:
        if "resumen" in overlay:
            data["resumen"] = overlay["resumen"]
        if "tagline" in overlay:
            data["tagline"] = overlay["tagline"]
        if "orden_habilidades" in overlay:
            # reordena habilidades poniendo las relevantes para esta vacante primero
            prioridad = overlay["orden_habilidades"]
            resto = [h for h in data["habilidades"] if h not in prioridad]
            data["habilidades"] = prioridad + resto
        if "tecnologias_destacadas" in overlay:
            destacadas = overlay["tecnologias_destacadas"]
            resto = [t for t in data["tecnologias"] if t not in destacadas]
            data["tecnologias"] = destacadas + resto
        if "experiencia_overrides" in overlay:
            # permite reemplazar bullets puntuales de una experiencia por id
            for override in overlay["experiencia_overrides"]:
                for exp in data["experiencia"]:
                    if exp["id"] == override["id"]:
                        exp["bullets"] = override["bullets"]

    template_path = BASE_DIR / f"template_{lang}.html"
    html = template_path.read_text(encoding="utf-8")

    replacements = {
        "{{NOMBRE}}": data["nombre"],
        "{{TITULO}}": data["titulo"],
        "{{TAGLINE}}": data["tagline"],
        "{{TELEFONO}}": data["telefono"],
        "{{EMAIL}}": data["email"],
        "{{UBICACION}}": data["ubicacion"],
        "{{RESUMEN_PARRAFOS}}": "".join(f"<p>{p}</p>" for p in data["resumen"]),
        "{{EXPERIENCIA}}": render_experiencia(data["experiencia"]),
        "{{HABILIDADES}}": render_li_list(data["habilidades"]),
        "{{TECNOLOGIAS}}": ", ".join(data["tecnologias"]) + ".",
        "{{EDU_ANIOS}}": data["educacion"]["anios"],
        "{{EDU_TITULO}}": data["educacion"]["titulo"],
        "{{IDIOMAS}}": render_idiomas(data["idiomas"]),
        "{{CERTIFICACIONES}}": render_certs(data["certificaciones"]),
    }

    for key, val in replacements.items():
        html = html.replace(key, val)

    return html


def generate_pdf(base_json_path, overlay_json_path, out_path, lang="es", browser=None):
    """
    browser: instancia opcional de un navegador Playwright ya abierto
    (browser.new_page() debe funcionar). Si no se pasa, este script abre y
    cierra su propia sesión de Playwright (uso standalone por CLI).

    IMPORTANTE: si esta función se llama desde un proceso que YA tiene
    Playwright corriendo (como main.py, que mantiene el navegador de
    LinkedIn abierto), hay que pasarle ese `browser` existente. Abrir un
    sync_playwright() nuevo dentro de otro ya activo en el mismo hilo tira
    el error "Sync API inside the asyncio loop".
    """
    base_data = load_json(base_json_path)
    overlay = load_json(overlay_json_path) if overlay_json_path else {}
    html_content = build_cv(base_data, overlay, lang=lang)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Guardamos también el HTML intermedio, útil para debug visual
    html_debug_path = out_path.with_suffix(".html")
    html_debug_path.write_text(html_content, encoding="utf-8")

    if browser is not None:
        _render_pdf(browser, html_content, out_path)
    else:
        with sync_playwright() as p:
            own_browser = p.chromium.launch()
            _render_pdf(own_browser, html_content, out_path)
            own_browser.close()

    print(f"CV generado: {out_path}")
    return out_path


def _render_pdf(browser, html_content, out_path):
    page = browser.new_page()
    page.set_content(html_content, wait_until="networkidle")
    page.pdf(
        path=str(out_path),
        format="A4",
        print_background=True,
        margin={"top": "0", "bottom": "0", "left": "0", "right": "0"},
    )
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", default="es", choices=["es", "en"])
    parser.add_argument("--base", default=None, help="Path al JSON base (default: data/cv_base_<lang>.json)")
    parser.add_argument("--overlay", default=None, help="Path al JSON de overlay (opcional)")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    base_path = args.base or (BASE_DIR.parent / "data" / f"cv_base_{args.lang}.json")
    generate_pdf(base_path, args.overlay, args.out, lang=args.lang)
