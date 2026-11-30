"""
Diagnóstico de la página nueva de LinkedIn. NO hace clic ni postula.

Uso:  python diag_linkedin.py "URL de búsqueda o de una vacante"
Guarda en output/debug/ el HTML y la lista de botones/links relevantes.
Ojo: el HTML incluye datos de tu cuenta; revisalo antes de compartirlo.
"""
import sys
from pathlib import Path

import yaml
from playwright.sync_api import sync_playwright

with open("config.yaml", encoding="utf-8") as f:
    cfg = yaml.safe_load(f)

url = sys.argv[1]
salida = Path("output/debug")
salida.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(cfg["navegador"]["perfil_dir"], headless=False)
    page = context.pages[0] if context.pages else context.new_page()
    page.goto(url, wait_until="domcontentloaded")
    input("Iniciá sesión si hace falta, esperá que cargue la página y presioná ENTER...")

    lineas = [f"URL final: {page.url}"]
    for el in page.locator("[componentkey^='job-card'], [componentkey^='JobDetails']").all():
        lineas.append(f"componentkey={el.get_attribute('componentkey')}")
    for el in page.locator("a[aria-label], button[aria-label]").all():
        lineas.append(f"aria-label={el.get_attribute('aria-label')!r} href={el.get_attribute('href')}")

    (salida / "diag.txt").write_text("\n".join(lineas), encoding="utf-8")
    (salida / "diag.html").write_text(page.content(), encoding="utf-8")
    context.close()

print(f"Listo: {salida / 'diag.txt'} y {salida / 'diag.html'}")
