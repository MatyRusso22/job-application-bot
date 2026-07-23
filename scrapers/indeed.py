"""
Scraper de Indeed Argentina.

Igual que LinkedIn: Indeed tiene detección anti-bot activa (Cloudflare/
challenge pages). Este scraper se detiene ante cualquier señal de bloqueo
y marca la vacante para revisión manual en lugar de intentar evadirlo.
Solo se automatiza "Indeed Apply" cuando es de 1 paso (CV + submit).
"""

from urllib.parse import quote
from scrapers.base import JobScraper, JobListing


class IndeedScraper(JobScraper):
    platform_name = "Indeed"
    login_url = "https://ar.indeed.com/account/login"
    requires_login = True

    SEARCH_URL = "https://ar.indeed.com/jobs?q={query}&l={location}"

    def search(self, page, keywords: list[str], cfg: dict) -> list[JobListing]:
        results = []
        seen_links = set()
        location = quote(",".join(cfg.get("ciudades_preferidas", ["Argentina"])[:1]))

        for kw in keywords:
            query = quote(kw)
            url = self.SEARCH_URL.format(query=query, location=location)
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(2000)

            if self.is_captcha_or_block(page):
                print(f"[Indeed] Bloqueo/CAPTCHA detectado buscando '{kw}'. Saltando.")
                continue

            cards = page.query_selector_all("div.job_seen_beacon")  # AJUSTAR SI CAMBIA
            for card in cards:
                try:
                    title_el = card.query_selector("h2.jobTitle a")  # AJUSTAR SI CAMBIA
                    if not title_el:
                        continue
                    titulo = title_el.inner_text().strip()
                    link = title_el.get_attribute("href")
                    if link and link.startswith("/"):
                        link = "https://ar.indeed.com" + link
                    if not link or link in seen_links:
                        continue
                    seen_links.add(link)

                    ubicacion_el = card.query_selector("div.companyLocation")
                    ubicacion = ubicacion_el.inner_text().strip() if ubicacion_el else ""

                    salario_el = card.query_selector("div.salary-snippet-container")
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
                    print(f"[Indeed] Error parseando card: {e}")

        return results

    def apply(self, page, job: JobListing, generar_cv_fn) -> str:
        page.goto(job.link, wait_until="domcontentloaded")
        page.wait_for_timeout(1500)

        if self.is_captcha_or_block(page):
            return "revision_manual"

        apply_btn = page.query_selector("button#indeedApplyButton")  # AJUSTAR SI CAMBIA
        if not apply_btn:
            return "revision_manual"  # aplica en sitio externo

        cv_path = generar_cv_fn()

        try:
            apply_btn.click()
            page.wait_for_timeout(2000)

            if self.is_captcha_or_block(page):
                return "revision_manual"

            file_input = page.query_selector('input[type="file"]')
            if file_input:
                file_input.set_input_files(cv_path)
                page.wait_for_timeout(1000)

            continue_btn = page.query_selector("button:has-text('Continuar')")
            submit_btn = page.query_selector("button:has-text('Postularme')")

            if submit_btn and not continue_btn:
                submit_btn.click()
                page.wait_for_timeout(1500)
                return "aplicado"

            # Si el flujo tiene pasos con preguntas del empleador, no adivinamos
            return "revision_manual"
        except Exception as e:
            print(f"[Indeed] Error al aplicar: {e}")
            return "error"
