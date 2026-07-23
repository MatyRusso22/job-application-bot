"""
Scraper de Computrabajo (Argentina).

Computrabajo permite ver listados de búsqueda sin login. El login solo hace
falta para el paso de postulación ("Aplicar").

NOTA IMPORTANTE: los selectores CSS de este scraper son un punto de partida
razonable según la estructura típica de Computrabajo, pero estos sitios
cambian su HTML con frecuencia. La primera vez que corras esto, si no trae
resultados, abrí el navegador en modo headless=false, mirá el HTML real con
el inspector, y ajustá los selectores marcados con "# AJUSTAR SI CAMBIA".
"""

from urllib.parse import quote
from scrapers.base import JobScraper, JobListing


class ComputrabajoScraper(JobScraper):
    platform_name = "Computrabajo"
    login_url = "https://www.computrabajo.com.ar/login"
    requires_login = True  # solo para aplicar, no para buscar

    SEARCH_URL = "https://www.computrabajo.com.ar/trabajo-de-{query}"

    def search(self, page, keywords: list[str], cfg: dict) -> list[JobListing]:
        results = []
        seen_links = set()

        for kw in keywords:
            query = quote(kw.replace(" ", "-"))
            url = self.SEARCH_URL.format(query=query)
            page.goto(url, wait_until="domcontentloaded")

            if self.is_captcha_or_block(page):
                print(f"[Computrabajo] Bloqueo/CAPTCHA detectado buscando '{kw}'. Saltando.")
                continue

            page.wait_for_timeout(1500)

            # AJUSTAR SI CAMBIA: tarjetas de resultado
            cards = page.query_selector_all("article.box_offer")
            for card in cards:
                try:
                    title_el = card.query_selector("h2 a")  # AJUSTAR SI CAMBIA
                    if not title_el:
                        continue
                    titulo = title_el.inner_text().strip()
                    link = title_el.get_attribute("href")
                    if link and link.startswith("/"):
                        link = "https://www.computrabajo.com.ar" + link
                    if not link or link in seen_links:
                        continue
                    seen_links.add(link)

                    ubicacion_el = card.query_selector("p.location_dot")  # AJUSTAR SI CAMBIA
                    ubicacion = ubicacion_el.inner_text().strip() if ubicacion_el else ""

                    salario_el = card.query_selector(".salary")  # AJUSTAR SI CAMBIA
                    salario = salario_el.inner_text().strip() if salario_el else None

                    results.append(JobListing(
                        titulo_publicacion=titulo,
                        link=link,
                        ubicacion=ubicacion,
                        puesto=titulo,
                        plataforma=self.platform_name,
                        salario=salario,
                    ))
                except Exception as e:
                    print(f"[Computrabajo] Error parseando card: {e}")

        return results

    def apply(self, page, job: JobListing, generar_cv_fn) -> str:
        """
        Intenta postularse a una vacante de Computrabajo.
        Retorna: "aplicado" | "revision_manual" | "error"
        """
        page.goto(job.link, wait_until="domcontentloaded")

        if self.is_captcha_or_block(page):
            return "revision_manual"

        # AJUSTAR SI CAMBIA: botón de postulación 1-click
        btn = page.query_selector("button.js-apply-link, a.js-apply-link")
        if not btn:
            return "revision_manual"

        # Confirmado que hay botón de postulación -> generamos el CV recién ahora
        cv_path = generar_cv_fn()

        try:
            btn.click()
            page.wait_for_timeout(2000)

            # Si aparece un formulario pidiendo adjuntar CV
            file_input = page.query_selector('input[type="file"]')
            if file_input:
                file_input.set_input_files(cv_path)
                page.wait_for_timeout(1000)
                submit = page.query_selector('button[type="submit"]')
                if submit:
                    submit.click()

            page.wait_for_timeout(1500)
            if self.is_captcha_or_block(page):
                return "revision_manual"
            return "aplicado"
        except Exception as e:
            print(f"[Computrabajo] Error al aplicar: {e}")
            return "error"
