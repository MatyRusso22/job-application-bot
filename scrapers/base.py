"""
Clase base para los scrapers de plataformas de empleo.

Cada scraper de plataforma hereda de JobScraper e implementa:
    - login(page): si la plataforma requiere sesión iniciada
    - search(page, keywords, config) -> list[JobListing]

JobListing es un dict con las claves:
    titulo_publicacion, link, ubicacion, puesto, salario, plataforma,
    descripcion (texto completo, usado luego para adaptar el CV)
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class JobListing:
    titulo_publicacion: str
    link: str
    ubicacion: str
    puesto: str
    plataforma: str
    salario: Optional[str] = None
    descripcion: str = ""

    def to_row(self):
        return {
            "Nombre de publicación": self.titulo_publicacion,
            "Link": self.link,
            "Ubicación": self.ubicacion,
            "Puesto": self.puesto,
            "Salario": self.salario or "",
            "Plataforma": self.plataforma,
        }


class JobScraper:
    """Interfaz base. Cada plataforma implementa su propia lógica de scraping."""

    platform_name = "base"
    login_url = None
    requires_login = True

    def __init__(self, cfg: dict = None):
        # cfg es la config global (config.yaml ya parseado). Se usa, por
        # ejemplo, para saber si "preguntas.auto_responder" está activado
        # y dónde está el banco de respuestas del usuario.
        self.cfg = cfg or {}

    def login(self, page, credentials: dict):
        """
        Abre la página de login y ESPERA a que el usuario complete el login
        manualmente (usuario/contraseña + posible 2FA/CAPTCHA), porque:
          1) No debemos automatizar el ingreso de credenciales sensibles sin
             que el usuario lo supervise.
          2) Los login forms de estas plataformas suelen tener detección de
             bots agresiva en el paso de autenticación.

        Con `usar_perfil_persistente: true` en config.yaml, esto solo hace
        falta la PRIMERA vez; las siguientes corridas reutilizan la sesión.
        """
        if not self.login_url:
            return
        page.goto(self.login_url)
        input(
            f"\n[{self.platform_name}] Iniciá sesión manualmente en la ventana del navegador. "
            f"Cuando hayas terminado (y veas tu perfil/feed), volvé acá y presioná ENTER..."
        )
        # Al presionar ENTER, la página puede seguir en medio de una redirección
        # (login -> feed). Esperamos a que termine antes de navegar a otro lado,
        # para evitar que choquen dos navegaciones al mismo tiempo.
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(2000)

    def search(self, page, keywords: list[str], cfg: dict) -> list[JobListing]:
        raise NotImplementedError

    def safe_goto(self, page, url: str, wait_until="domcontentloaded", retries=2):
        """
        Igual que page.goto, pero reintenta si la navegación es interrumpida
        por otra navegación en curso (típico justo después de un login/redirect
        que todavía no terminó). Evita que el bot se caiga por un problema de
        timing en vez de un error real.
        """
        last_error = None
        for attempt in range(retries + 1):
            try:
                page.goto(url, wait_until=wait_until)
                return
            except Exception as e:
                last_error = e
                if "interrupted by another navigation" in str(e):
                    page.wait_for_timeout(1500)
                    continue
                raise
        raise last_error

    def is_captcha_or_block(self, page) -> bool:
        """
        Detección de CAPTCHA / bloqueo anti-bot basada en señales específicas
        y verificables, NO en palabras sueltas dentro del texto de la página
        (eso daba falsos positivos: páginas normales con links de "seguridad"
        o "privacidad" en el footer se marcaban como bloqueadas sin estarlo).

        Señales que usamos:
          1. La URL actual es una URL de checkpoint/challenge conocida.
          2. Hay un iframe de reCAPTCHA/hCaptcha/Arkose en la página.
          3. Hay un elemento con id/clase típica de estos widgets de captcha.
        """
        try:
            url = page.url.lower()
            url_indicators = [
                "/checkpoint/challenge", "/checkpoint/lg/", "authwall",
                "/challenge?", "sorry/index",  # Google "unusual traffic" page
            ]
            for ind in url_indicators:
                if ind in url:
                    print(f"    [debug] bloqueo detectado por URL ('{ind}' en {page.url})")
                    return True

            captcha_selectors = [
                "iframe[src*='recaptcha']",
                "iframe[src*='hcaptcha']",
                "iframe[title*='recaptcha' i]",
                "div#captcha",
                "div.g-recaptcha",
                "#arkose-container",
                "iframe[src*='arkoselabs']",
            ]
            for sel in captcha_selectors:
                el = page.query_selector(sel)
                # OJO: LinkedIn (y otros sitios) dejan estos contenedores
                # presentes en el HTML como infraestructura preparada, aunque
                # no haya ningún desafío activo. Si solo chequeamos que
                # "existe" el elemento, da falso positivo en páginas
                # totalmente normales. Por eso exigimos que además esté
                # VISIBLE en pantalla.
                if el and el.is_visible():
                    print(f"    [debug] bloqueo detectado por selector visible: {sel}")
                    return True

            return False
        except Exception:
            return False
