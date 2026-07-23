"""
Scraper de Glassdoor Argentina.

Glassdoor suele requerir login incluso para ver el detalle completo de
algunas publicaciones, y tiene modales de "regístrate para continuar" que
pueden confundirse con bloqueos reales. Se trata con la misma lógica
conservadora que el resto: ante cualquier duda, revisión manual.
"""

from urllib.parse import quote
from scrapers.base import JobScraper, JobListing


class GlassdoorScraper(JobScraper):
    platform_name = "Glassdoor"
    login_url = "https://www.glassdoor.com.ar/profile/login_input.htm"
    requires_login = True

    SEARCH_URL = "https://www.glassdoor.com.ar/Empleo/index.htm?sc.keyword={query}"

    def search(self, page, keywords: list[str], cfg: dict) -> list[JobListing]:
        results = []
        seen_links = set()

        for kw in keywords:
            query = quote(kw)
            url = self.SEARCH_URL.format(query=query)
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(2000)

            if self.is_captcha_or_block(page):
                print(f"[Glassdoor] Bloqueo/CAPTCHA detectado buscando '{kw}'. Saltando.")
                continue

            # Cerrar modal de login/registro si aparece, sin interactuar con él
            close_btn = page.query_selector("button[alt='Close']")  # AJUSTAR SI CAMBIA
            if close_btn:
                close_btn.click()
                page.wait_for_timeout(500)

            cards = page.query_selector_all("li.JobsList_jobListItem__wjTHv")  # AJUSTAR SI CAMBIA
            for card in cards:
                try:
                    title_el = card.query_selector("a.JobCard_jobTitle__GLyJ1")  # AJUSTAR SI CAMBIA
                    if not title_el:
                        continue
                    titulo = title_el.inner_text().strip()
                    link = title_el.get_attribute("href")
                    if link and link.startswith("/"):
                        link = "https://www.glassdoor.com.ar" + link
                    if not link or link in seen_links:
                        continue
                    seen_links.add(link)

                    ubicacion_el = card.query_selector("div.JobCard_location__N_iYE")
                    ubicacion = ubicacion_el.inner_text().strip() if ubicacion_el else ""

                    salario_el = card.query_selector("div.JobCard_salaryEstimate__QpbTW")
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
                    print(f"[Glassdoor] Error parseando card: {e}")

        return results

    def apply(self, page, job: JobListing, generar_cv_fn) -> str:
        # Glassdoor mayormente redirige a sitios externos o a Indeed para postular.
        # No forzamos automatización ahí: siempre queda para revisión manual.
        # No llamamos a generar_cv_fn() -> no generamos CV para esto.
        return "revision_manual"
