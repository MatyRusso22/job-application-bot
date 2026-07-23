"""
main.py - Orquestador del Job Bot

Flujo:
  1. Abre un navegador Playwright con perfil persistente (tu sesión queda
     guardada entre corridas).
  2. Para cada plataforma activa en config.yaml:
       a. Login manual la primera vez (con perfil persistente, después no
          hace falta).
       b. Busca vacantes según tus keywords/ubicación.
       c. Filtra por exclusiones.
       d. Para cada vacante nueva: genera un CV adaptado (overlay vía Claude
          si ANTHROPIC_API_KEY está seteada; si no, usa el CV base sin
          adaptar) e intenta aplicar automáticamente.
  3. Registra TODO en el Excel (aplicado o revisión manual), con hyperlink.

Uso:
    python main.py                  # corre todas las plataformas activas
    python main.py --plataformas linkedin computrabajo
    python main.py --solo-buscar    # no aplica, solo busca y llena el excel
"""

import argparse
import yaml
from pathlib import Path
from datetime import datetime

from playwright.sync_api import sync_playwright

from scrapers.linkedin import LinkedInScraper

from cv_generator.generate_cv import generate_pdf
from excel_export import export_jobs

import json
import os

SCRAPERS = {
    "linkedin": LinkedInScraper,
}


def load_config():
    with open("config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def excluir_vacante(job, exclusiones: dict) -> bool:
    texto = f"{job.titulo_publicacion} {job.puesto}".lower()
    for empresa in exclusiones.get("empresas", []):
        if empresa.lower() in texto:
            return True
    for palabra in exclusiones.get("palabras_clave_excluir", []):
        if palabra.lower() in texto:
            return True
    return False


def generar_cv_para_vacante(job, cfg, idx: int, pdf_browser) -> str:
    """Genera un CV PDF adaptado a la vacante. Devuelve el path."""
    lang = cfg["cv"]["idioma_default"]
    base_path = cfg["cv"][f"base_json_{lang}"]
    out_path = f"output/cvs/CV_{idx}_{job.plataforma}.pdf"

    overlay = {}
    if cfg["cv"].get("usar_ia_para_overlay") and os.environ.get("ANTHROPIC_API_KEY"):
        try:
            from cv_generator.overlay_generator import generar_overlay
            with open(base_path, encoding="utf-8") as f:
                cv_base = json.load(f)
            overlay = generar_overlay(cv_base, job.descripcion or job.titulo_publicacion, job.puesto)
        except Exception as e:
            print(f"[main] No se pudo generar overlay con IA, uso CV base sin adaptar: {e}")

    overlay_path = None
    if overlay:
        overlay_path = f"output/cvs/overlay_{idx}.json"
        Path(overlay_path).parent.mkdir(parents=True, exist_ok=True)
        with open(overlay_path, "w", encoding="utf-8") as f:
            json.dump(overlay, f, ensure_ascii=False, indent=2)

    generate_pdf(base_path, overlay_path, out_path, lang=lang, browser=pdf_browser)
    return out_path


def run(plataformas_filtro=None, solo_buscar=False, max_por_plataforma=None):
    cfg = load_config()
    busqueda_cfg = cfg["busqueda"]
    excel_path = cfg["excel"]["archivo_salida"]

    plataformas_activas = [
        name for name, pcfg in cfg["plataformas"].items()
        if pcfg.get("activo") and (not plataformas_filtro or name in plataformas_filtro)
    ]

    with sync_playwright() as p:
        profile_dir = cfg["navegador"]["perfil_dir"]
        Path(profile_dir).mkdir(exist_ok=True)

        context = p.chromium.launch_persistent_context(
            profile_dir,
            headless=cfg["navegador"]["headless"],
        )
        page = context.pages[0] if context.pages else context.new_page()

        # Browser aparte (headless, invisible) dedicado a renderizar los PDFs
        # de CV. Reutiliza el mismo Playwright `p` en vez de abrir uno nuevo
        # por cada vacante (eso rompía con "Sync API inside asyncio loop").
        pdf_browser = None
        if not solo_buscar:
            pdf_browser = p.chromium.launch()

        idx_global = 0

        for plataforma in plataformas_activas:
            scraper_cls = SCRAPERS[plataforma]
            scraper = scraper_cls(cfg)
            print(f"\n=== {scraper.platform_name} ===")

            if scraper.requires_login:
                scraper.login(page, credentials={})

            jobs = scraper.search(page, busqueda_cfg["keywords"], busqueda_cfg["ubicacion"])
            print(f"[{scraper.platform_name}] {len(jobs)} vacantes encontradas antes de filtrar")

            jobs = [j for j in jobs if not excluir_vacante(j, busqueda_cfg["exclusiones"])]
            print(f"[{scraper.platform_name}] {len(jobs)} vacantes tras aplicar exclusiones")

            if max_por_plataforma:
                jobs = jobs[:max_por_plataforma]
                print(f"[{scraper.platform_name}] Limitado a {len(jobs)} vacantes por --max")

            filas_para_excel = []

            for job in jobs:
                idx_global += 1
                estado = "Requiere revisión manual"

                if not solo_buscar:
                    apply_page = None
                    try:
                        # Pestaña nueva por vacante: el estado "pegajoso" de
                        # LinkedIn (qué CV quedó seleccionado para Easy Apply)
                        # vive en sessionStorage, que es por pestaña. Una
                        # pestaña nueva dentro del mismo contexto mantiene el
                        # login (cookies compartidas) pero resetea eso, así
                        # cada vacante puede mostrar el selector de CV de nuevo.
                        apply_page = context.new_page()
                        generar_cv_fn = lambda j=job, i=idx_global: generar_cv_para_vacante(j, cfg, i, pdf_browser)
                        resultado = scraper.apply(apply_page, job, generar_cv_fn)
                        estado = {
                            "aplicado": "Aplicado",
                            "revision_manual": "Requiere revisión manual",
                            "error": "Error al aplicar",
                        }.get(resultado, "Requiere revisión manual")
                    except NotImplementedError:
                        estado = "Requiere revisión manual"
                    except Exception as e:
                        print(f"[main] Error procesando vacante {job.link}: {e}")
                        estado = "Error al aplicar"
                    finally:
                        if apply_page:
                            apply_page.close()

                row = job.to_row()
                row["Estado"] = estado
                row["Fecha"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                filas_para_excel.append(row)

            export_jobs(filas_para_excel, estado_default="Requiere revisión manual", excel_path=excel_path)

        if pdf_browser:
            pdf_browser.close()
        context.close()

    print(f"\nListo. Resultados en {excel_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plataformas", nargs="*", default=None,
                         help="Subconjunto de plataformas a correr (default: todas las activas en config.yaml)")
    parser.add_argument("--solo-buscar", action="store_true",
                         help="Solo busca y llena el Excel, no intenta aplicar ni genera CVs")
    parser.add_argument("--max", type=int, default=None,
                         help="Límite de vacantes a procesar por plataforma (útil para probar antes de correr todo)")
    args = parser.parse_args()

    run(plataformas_filtro=args.plataformas, solo_buscar=args.solo_buscar, max_por_plataforma=args.max)
