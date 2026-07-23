"""
Scraper de Bumeran (Argentina).

Mismo criterio que Computrabajo: búsqueda pública, login solo para postular.
Selectores marcados con "# AJUSTAR SI CAMBIA" deben validarse contra el HTML
real la primera vez que se corra (los sitios cambian su estructura seguido).
"""

from urllib.parse import quote
from scrapers.base import JobScraper, JobListing


class BumeranScraper(JobScraper):
    platform_name = "Bumeran"
    login_url = "https://www.bumeran.com.ar/login.html"
    requires_login = True

    SEARCH_URL = "https://www.bumeran.com.ar/empleos-busqueda-{query}.html"

    def search(self, page, keywords: list[str], cfg: dict) -> list[JobListing]:
        results = []
        seen_links = set()

        for kw in keywords:
            query = quote(kw.replace(" ", "-"))
            url = self.SEARCH_URL.format(query=query)
            page.goto(url, wait_until="domcontentloaded")

            if self.is_captcha_or_block(page):
                print(f"[Bumeran] Bloqueo/CAPTCHA detectado buscando '{kw}'. Saltando.")
                continue

            page.wait_for_timeout(1500)

            cards = page.query_selector_all("a[data-testid='joblistcard']")  # AJUSTAR SI CAMBIA
            for card in cards:
                try:
                    link = card.get_attribute("href")
                    if link and link.startswith("/"):
                        link = "https://www.bumeran.com.ar" + link
                    if not link or link in seen_links:
                        continue
                    seen_links.add(link)

                    titulo_el = card.query_selector("h3")  # AJUSTAR SI CAMBIA
                    titulo = titulo_el.inner_text().strip() if titulo_el else ""

                    ubicacion_el = card.query_selector("[data-testid='joblistcard-location']")  # AJUSTAR
                    ubicacion = ubicacion_el.inner_text().strip() if ubicacion_el else ""

                    salario_el = card.query_selector("[data-testid='joblistcard-salary']")  # AJUSTAR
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
                    print(f"[Bumeran] Error parseando card: {e}")

        return results

    def apply(self, page, job: JobListing, generar_cv_fn) -> str:
        page.goto(job.link, wait_until="domcontentloaded")
        if self.is_captcha_or_block(page):
            return "revision_manual"

        btn = page.query_selector("button[data-testid='apply-button']")  # AJUSTAR SI CAMBIA
        if not btn:
            return "revision_manual"

        cv_path = generar_cv_fn()

        try:
            btn.click()
            page.wait_for_timeout(2000)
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
            print(f"[Bumeran] Error al aplicar: {e}")
            return "error"
