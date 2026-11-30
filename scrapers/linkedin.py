"""
Scraper de LinkedIn.

IMPORTANTE sobre LinkedIn en particular:
  - Tiene el sistema anti-bot más agresivo de todas las plataformas acá
    contempladas. Es muy probable que dispare verificaciones (checkpoints,
    "unusual activity", CAPTCHA) incluso con sesión logueada y navegación
    lenta.
  - Este scraper NO intenta evadir esas verificaciones. Cuando las detecta
    (is_captcha_or_block), se detiene y marca la vacante como
    "revision_manual" en el Excel para que la resuelvas vos a mano.
  - Recomendación práctica: correr esto con pausas largas entre acciones
    (ya configurado abajo) y no en paralelo con otras plataformas, para
    minimizar el riesgo de que LinkedIn marque la cuenta.
  - Solo se automatiza el "Easy Apply" de 1-2 pasos (CV + posible pregunta
    simple). Postulaciones que redirigen al sitio de la empresa quedan
    siempre para aplicación manual.
"""

import re
from urllib.parse import quote
from scrapers.base import JobScraper, JobListing
from scrapers.answer_bank import cargar_banco_respuestas, buscar_respuesta

print(f"    [debug] Cargando scrapers/linkedin.py desde: {__file__}")


class LinkedInScraper(JobScraper):
    platform_name = "LinkedIn"
    login_url = "https://www.linkedin.com/login"
    requires_login = True

    SEARCH_URL = (
        "https://www.linkedin.com/jobs/search/?keywords={query}"
        "&f_TPR=r604800"  # últimos 7 días
    )
    CARD_PREFIX = "job-card-component-ref-"

    def _guardar_debug_html(self, page, kw: str):
        """Guarda el HTML completo de la página en la primera búsqueda,
        para poder ajustar los selectores CSS sin adivinar."""
        from pathlib import Path
        debug_dir = Path("output/debug")
        debug_dir.mkdir(parents=True, exist_ok=True)
        debug_path = debug_dir / "linkedin_search_debug.html"
        debug_path.write_text(page.content(), encoding="utf-8")
        print(f"    [debug] HTML de '{kw}' guardado en {debug_path}")

    def search(self, page, keywords: list[str], cfg: dict) -> list[JobListing]:
        results = []
        seen_links = set()
        # La búsqueda nueva ignora "location=" en texto libre: usa geoId.
        geo_id = cfg.get("linkedin_geo_id")
        if not geo_id:
            print("[LinkedIn] Falta busqueda.ubicacion.linkedin_geo_id en config.yaml: "
                  "LinkedIn va a usar la última ubicación de tu cuenta.")
        primera_busqueda = True

        for kw in keywords:
            query = quote(kw)
            url = self.SEARCH_URL.format(query=query)
            if geo_id:
                url += f"&geoId={geo_id}"
            if cfg.get("linkedin_solo_easy_apply", True):
                url += "&f_AL=true"
            self.safe_goto(page, url, wait_until="domcontentloaded")
            page.wait_for_timeout(2500)  # LinkedIn es sensible a navegación rápida

            if self.is_captcha_or_block(page):
                print(f"[LinkedIn] Checkpoint/CAPTCHA detectado buscando '{kw}'. Deteniendo esta keyword.")
                continue

            selector_cards = f"[componentkey^='{self.CARD_PREFIX}']"
            try:
                page.wait_for_selector(selector_cards, timeout=15000)
                page.hover(selector_cards)  # el scroll va sobre la lista
            except Exception:
                print(f"[LinkedIn] No aparecieron tarjetas para '{kw}'.")

            # Scroll para cargar más resultados (lazy load)
            for _ in range(5):
                page.mouse.wheel(0, 1500)
                page.wait_for_timeout(800)

            cards = page.query_selector_all(selector_cards)
            print(f"    [debug] '{kw}': {len(cards)} tarjetas crudas encontradas con el selector actual")

            if primera_busqueda:
                self._guardar_debug_html(page, kw)
                primera_busqueda = False

            resultados_antes = len(results)
            for card in cards:
                try:
                    job_id = card.get_attribute("componentkey")[len(self.CARD_PREFIX):]
                    if not job_id.isdigit():
                        continue

                    link = f"https://www.linkedin.com/jobs/view/{job_id}/"
                    if link in seen_links:
                        continue

                    titulo, empresa, ubicacion = self._parsear_texto_card(card.inner_text())
                    if not titulo:
                        continue
                    seen_links.add(link)

                    results.append(JobListing(
                        titulo_publicacion=f"{titulo} - {empresa}".strip(" -"),
                        link=link,
                        ubicacion=ubicacion,
                        puesto=titulo,
                        plataforma=self.platform_name,
                        salario=None,  # LinkedIn rara vez muestra salario en el listado
                    ))
                except Exception as e:
                    print(f"[LinkedIn] Error parseando card: {e}")

            print(f"    [debug] '{kw}': {len(results) - resultados_antes} vacantes parseadas con éxito de {len(cards)} tarjetas")

        return results

    @staticmethod
    def _parsear_texto_card(texto: str):
        """
        Las clases de la página nueva son generadas, así que leemos el texto
        visible: título, empresa, ubicación. Descarta líneas repetidas (el
        título suele venir duplicado para lectores de pantalla).
        """
        lineas = []
        for linea in texto.splitlines():
            linea = re.sub(r"\s*\((Verified job|Empleo verificado)\)", "", linea).strip(" ·")
            if linea and linea not in lineas:
                lineas.append(linea)
        lineas += [""] * 3
        return lineas[0], lineas[1], lineas[2]

    def apply(self, page, job: JobListing, generar_cv_fn) -> str:
        print(f"    [debug] apply() VERSION-CON-ESPERA-MODAL ejecutándose para {job.link}")
        self.safe_goto(page, job.link, wait_until="domcontentloaded")
        page.wait_for_timeout(2000)

        if self.is_captcha_or_block(page):
            return "revision_manual"

        # AJUSTADO: LinkedIn usa clases CSS hasheadas que cambian por build
        # (ej "_06d066a1 d12a5736..."), así que no sirven como selector
        # estable. En cambio, el atributo de accesibilidad aria-label SÍ es
        # estable (no lo pueden sacar sin romper el sitio para lectores de
        # pantalla). Contemplamos español e inglés por si la cuenta tiene
        # el idioma de LinkedIn distinto.
        # Match por prefijo ("Easy Apply to this job") y, como respaldo
        # independiente del idioma, por el link a /apply de ESTA vacante.
        job_id = job.link.rstrip("/").split("/")[-1]
        selector_btn = (
            "a[aria-label^='Solicitud sencilla' i], button[aria-label^='Solicitud sencilla' i], "
            "a[aria-label^='Easy Apply' i], button[aria-label^='Easy Apply' i], "
            f"a[href*='/jobs/view/{job_id}/apply']"
        )
        easy_apply_locator = page.locator(selector_btn).first
        try:
            easy_apply_locator.wait_for(state="visible", timeout=10000)
        except Exception:
            pass
        if easy_apply_locator.count() == 0:
            self._guardar_debug_html_detalle(page, job.link, "linkedin_job_detail_debug.html")
            # No es Easy Apply -> redirige al sitio externo de la empresa.
            # No generamos CV para esto: sería trabajo desperdiciado.
            return "revision_manual"

        # Recién ACÁ, confirmado que es Solicitud sencilla, generamos el CV
        # adaptado a esta vacante puntual (evita generar PDFs de más para
        # vacantes que terminan siendo de aplicación externa).
        descripcion = page.locator(f"[componentkey='JobDetails_AboutTheJob_{job_id}']")
        if descripcion.count():
            job.descripcion = descripcion.first.inner_text().strip()

        cv_path = generar_cv_fn()

        try:
            # locator.click() hace scroll automático y espera a que el
            # elemento esté realmente visible/clickeable, a diferencia de
            # query_selector().click() que puede fallar en silencio si el
            # elemento todavía no es interactuable.
            easy_apply_locator.scroll_into_view_if_needed()

            # HIPÓTESIS NUEVA: el click puede abrir una pestaña/ventana nueva
            # en vez de un modal en la misma página (común en flujos SDUI).
            # Si no detectamos eso, buscaríamos el modal en la pestaña
            # equivocada y nunca lo encontraríamos.
            context = page.context
            pestanas_antes = set(context.pages)
            easy_apply_locator.click()
            page.wait_for_timeout(1500)
            pestanas_nuevas = [p for p in context.pages if p not in pestanas_antes]

            if pestanas_nuevas:
                print(f"    [debug] Se abrió una pestaña nueva tras el click ({len(pestanas_nuevas)}). Cambiando el foco a ella.")
                page = pestanas_nuevas[0]
                page.wait_for_load_state("domcontentloaded", timeout=10000)
                page.wait_for_timeout(1000)

            # El link a veces dispara una navegación real a la URL "/apply/"
            # antes de que esa página abra el modal vía JS. Le damos margen
            # a eso primero.
            page.wait_for_timeout(1200)
            if "/apply/" in page.url:
                try:
                    page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:
                    pass
                page.wait_for_timeout(1000)

            # Esperamos explícitamente a que aparezca el modal (en vez de un
            # tiempo fijo), porque el flujo "SDUI" de LinkedIn puede tardar
            # variablemente en renderizar. Le damos más margen que antes.
            try:
                page.wait_for_selector("div[role='dialog']", timeout=12000)
            except Exception:
                # No apareció ningún modal: guardamos el HTML para revisar
                # qué pasó (puede que el click no haya abierto nada, o que
                # el modal use otra estructura).
                print(f"    [debug] Modal no apareció. URL actual: {page.url}")
                self._guardar_debug_html_detalle(page, job.link, "linkedin_apply_modal_debug.html")
                return "revision_manual"

            if self.is_captcha_or_block(page):
                return "revision_manual"

            modal = page.query_selector("div[role='dialog']")
            if not modal:
                self._guardar_debug_html_detalle(page, job.link, "linkedin_apply_modal_debug.html")
                return "revision_manual"

            # Guardamos SIEMPRE el HTML del primer paso del modal (donde
            # suele estar la selección/carga de CV), para poder confirmar
            # si LinkedIn muestra una lista de currículums ya subidos con
            # uno preseleccionado, en vez de un input de carga directo.
            self._guardar_debug_html_detalle(
                page, job.link, "linkedin_apply_paso_cv_debug.html", elemento=modal
            )

            # Intentamos subir el CV nuevo si hay un input de carga directo.
            file_input = modal.query_selector('input[type="file"]')
            if file_input:
                file_input.set_input_files(cv_path)
                page.wait_for_timeout(1000)
                print(f"    [debug] CV subido vía input[type=file] para {job.link}: {cv_path}")
            else:
                print(f"    [debug] No se encontró input[type=file] en el paso inicial para {job.link}. "
                      f"Puede estar reutilizando un CV ya subido antes (revisar linkedin_apply_paso_cv_debug.html).")

            MAX_PASOS = 8
            for paso_num in range(1, MAX_PASOS + 1):
                modal = page.query_selector("div[role='dialog']")
                if not modal:
                    # El modal desapareció sin que detectáramos un botón de
                    # "Enviar". Puede ser que en realidad SÍ se haya enviado
                    # (y el modal se cerró solo tras el éxito) o que haya
                    # pasado algo inesperado. Buscamos alguna confirmación
                    # de éxito visible en la página antes de concluir.
                    page.wait_for_timeout(800)
                    contenido = page.content().lower()
                    indicios_exito = [
                        "se envió tu solicitud", "solicitud enviada",
                        "tu solicitud fue enviada", "application sent",
                        "your application was sent",
                    ]
                    if any(ind in contenido for ind in indicios_exito):
                        print(f"    [debug] Modal se cerró y se detectó confirmación de envío en {job.link}")
                        return "aplicado"

                    print(f"    [debug] Modal desapareció sin confirmación clara en {job.link}. "
                          f"Guardando página completa para revisar.")
                    self._guardar_debug_html_detalle(page, job.link, "linkedin_apply_modal_desaparecio_debug.html")
                    return "revision_manual"

                # CRÍTICO: chequeamos si el paso ACTUAL tiene preguntas reales
                # sin responder ANTES de tocar cualquier botón (Enviar, Revisar
                # o Siguiente). Si no hacemos esto primero, el bot puede
                # quedarse clickeando "Revisar" repetidamente sobre un paso
                # con preguntas del empleador sin completar (LinkedIn no dejar
                # avanzar y solo muestra un error de validación, pero nosotros
                # no nos dábamos cuenta y desperdiciábamos todos los intentos
                # en el mismo paso trabado).
                if not self._resolver_paso(modal, job.link):
                    print(f"    [debug] Paso {paso_num}/{MAX_PASOS} con pregunta(s) sin responder en "
                          f"{job.link}, requiere revisión manual")
                    self._guardar_debug_html_detalle(
                        page, job.link, "linkedin_apply_modal_pregunta_debug.html", elemento=modal
                    )
                    return "revision_manual"

                submit_btn = modal.query_selector(
                    "button[aria-label='Enviar solicitud'], button[aria-label='Submit application']"
                )
                if submit_btn:
                    print(f"    [debug] Paso {paso_num}/{MAX_PASOS}: clickeando 'Enviar solicitud' en {job.link}")
                    submit_btn.click()
                    page.wait_for_timeout(1500)
                    print(f"    [debug] APLICADO con éxito: {job.link}")
                    return "aplicado"

                review_btn = modal.query_selector(
                    "button[aria-label='Revisar tu solicitud'], button[aria-label='Review your application']"
                )
                if review_btn:
                    print(f"    [debug] Paso {paso_num}/{MAX_PASOS}: clickeando 'Revisar' en {job.link}")
                    review_btn.click()
                    page.wait_for_timeout(2000)
                    continue

                next_btn = modal.query_selector(
                    "button[aria-label='Ir al siguiente paso'], "
                    "button[aria-label='Continuar a la siguiente etapa'], "
                    "button[aria-label='Continue to next step']"
                )
                if not next_btn:
                    # Ni "siguiente" ni "revisar" ni "enviar": paso desconocido.
                    print(f"    [debug] Modal abierto pero sin botones reconocidos en {job.link}")
                    self._guardar_debug_html_detalle(
                        page, job.link, "linkedin_apply_modal_buttons_debug.html", elemento=modal
                    )
                    return "revision_manual"

                # Ya confirmamos arriba que no hay campos obligatorios vacíos
                # en este paso -> avanzamos solos.
                print(f"    [debug] Paso {paso_num}/{MAX_PASOS}: todo completo, avanzando en {job.link}")
                next_btn.click()
                page.wait_for_timeout(2200)

            print(f"    [debug] Se agotaron los {MAX_PASOS} pasos máximos en {job.link}. Guardando último paso.")
            modal_final = page.query_selector("div[role='dialog']")
            self._guardar_debug_html_detalle(
                page, job.link, "linkedin_apply_max_pasos_debug.html", elemento=modal_final
            )
            return "revision_manual"

        except Exception as e:
            print(f"[LinkedIn] Error al aplicar: {e}")
            return "error"


    def _guardar_debug_html_detalle(self, page, url: str, filename: str, elemento=None):
        from pathlib import Path
        debug_dir = Path("output/debug")
        debug_dir.mkdir(parents=True, exist_ok=True)
        debug_path = debug_dir / filename
        contenido = elemento.inner_html() if elemento else page.content()
        debug_path.write_text(contenido, encoding="utf-8")
        print(f"    [debug] Selector no encontrado en {url}. HTML guardado en {debug_path}")

    def _resolver_paso(self, modal, job_link: str) -> bool:
        """
        Revisa los campos obligatorios del paso actual. Devuelve True si el
        paso queda completamente respondido (se puede avanzar), False si
        falta algo que requiere criterio humano.

        Importante: estos formularios son componentes de React, que muchas
        veces no reflejan el valor actual en el atributo HTML "value"/
        "selected" aunque se vea completo en pantalla. Por eso usamos
        input_value(), que consulta el estado real del elemento en el DOM
        vivo, en vez de parsear el HTML.

        Si `preguntas.auto_responder` está activado en config.yaml, para
        cada campo vacío se busca una coincidencia en el banco de
        respuestas del usuario (data/respuestas.yaml por defecto) y, si
        hay match, se completa. Si NO hay match, o el auto-respondedor
        está apagado, el campo cuenta como sin responder y el paso queda
        para revisión manual — nunca se inventa una respuesta.
        """
        preguntas_cfg = self.cfg.get("preguntas", {})
        auto_responder = preguntas_cfg.get("auto_responder", False)
        banco = {}
        if auto_responder:
            banco_path = preguntas_cfg.get("banco_respuestas", "data/respuestas.yaml")
            banco = cargar_banco_respuestas(banco_path)

        PLACEHOLDERS_VACIOS = {"selecciona una opción", "select an option"}
        selectores_obligatorios = [
            "input[required]", "input[aria-required='true']",
            "select[required]", "select[aria-required='true']",
            "textarea[required]", "textarea[aria-required='true']",
        ]

        todo_completo = True
        preguntas_sin_responder = []

        for sel in selectores_obligatorios:
            for campo in modal.query_selector_all(sel):
                tipo = (campo.get_attribute("type") or "").lower()
                if tipo in ("radio", "checkbox", "file"):
                    # No los auto-respondemos (por ahora): por seguridad,
                    # siempre quedan para revisión manual.
                    todo_completo = False
                    continue

                try:
                    valor_actual = campo.input_value()
                except Exception:
                    todo_completo = False
                    continue

                vacio = (
                    not valor_actual or not valor_actual.strip()
                    or valor_actual.strip().lower() in PLACEHOLDERS_VACIOS
                )
                if not vacio:
                    continue  # ya está completo, seguimos con el próximo campo

                if not auto_responder:
                    todo_completo = False
                    continue

                label_texto = self._obtener_label_de_campo(modal, campo)
                match = buscar_respuesta(label_texto, banco)
                if not match:
                    todo_completo = False
                    preguntas_sin_responder.append(label_texto)
                    continue

                valor_a_cargar = str(match.get("valor", ""))
                try:
                    tag = campo.evaluate("el => el.tagName").lower()
                    if tag == "select":
                        self._seleccionar_opcion(campo, valor_a_cargar)
                    else:
                        campo.fill(valor_a_cargar)
                    print(f"    [debug] Auto-respondida en {job_link}: "
                          f"'{label_texto[:70]}' -> '{valor_a_cargar}'")
                except Exception as e:
                    print(f"    [debug] Error auto-completando '{label_texto[:70]}' en {job_link}: {e}")
                    todo_completo = False
                    preguntas_sin_responder.append(label_texto)

        if preguntas_sin_responder:
            print(f"    [debug] Preguntas sin respuesta en el banco para {job_link}: "
                  f"{preguntas_sin_responder}")

        return todo_completo

    def _obtener_label_de_campo(self, modal, campo) -> str:
        """Intenta obtener el texto de la pregunta asociada a un campo."""
        try:
            campo_id = campo.get_attribute("id")
            if campo_id:
                label_el = modal.query_selector(f"label[for='{campo_id}']")
                if label_el:
                    texto = label_el.inner_text().strip()
                    if texto:
                        return texto
        except Exception:
            pass
        return campo.get_attribute("aria-label") or ""

    def _seleccionar_opcion(self, campo, valor_deseado: str):
        """
        Selecciona, dentro de un <select>, la opción cuyo texto visible o
        value matchee (comparación exacta, sin distinguir mayúsculas) el
        valor deseado. Si no hay ninguna coincidencia exacta, no selecciona
        nada (evita elegir una opción "parecida" que podría ser incorrecta).
        """
        valor_norm = valor_deseado.strip().lower()
        for opt in campo.query_selector_all("option"):
            texto_opt = (opt.inner_text() or "").strip().lower()
            value_opt = (opt.get_attribute("value") or "").strip().lower()
            if valor_norm in (texto_opt, value_opt):
                campo.select_option(value=opt.get_attribute("value"))
                return
        raise ValueError(f"Ninguna opción del select matchea '{valor_deseado}'")
