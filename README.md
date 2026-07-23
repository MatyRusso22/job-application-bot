# Job Bot - Plantilla general

Bot que busca vacantes según tus propias palabras clave (cualquier carrera:
abogacía, contabilidad, diseño, lo que sea), adapta tu CV automáticamente a
cada una (manteniendo el diseño), intenta aplicar cuando el formulario es
simple, y registra todo en un Excel.

## 🚀 Puesta en marcha (antes de tocar código)

1. **Instalá las dependencias** (ver sección de abajo).
2. **Copiá los archivos de ejemplo a sus nombres reales** (los `.example`
   están gitignoreados en sus versiones reales para que nunca subas por
   error tus datos personales a un fork/repo propio):
   ```bash
   cp data/cv_base_es.json.example data/cv_base_es.json
   cp data/cv_base_en.json.example data/cv_base_en.json
   cp data/respuestas.yaml.example data/respuestas.yaml   # solo si vas a usar el auto-respondedor
   ```
3. **Armá tu propio CV base**: la forma más fácil es abrir una conversación
   con Claude, subir tu CV actual (PDF o Word), y pedirle textualmente:
   > "Necesito que completes el archivo data/cv_base_es.json de este
   > proyecto de job-bot, a partir de mi CV adjunto. Seguí la misma
   > estructura que ya tiene el archivo (nombre, titulo, tagline,
   > resumen, experiencia, habilidades, tecnologias, educacion, idiomas,
   > certificaciones)."

   Adjuntá también `cv_generator/template_es.html` para que Claude pueda
   ajustar los colores/diseño si tu CV original tiene una estética
   particular (columnas, colores, etc.), igual que se hizo en el proyecto
   original.
4. **Editá `config.yaml`**: reemplazá los `keywords` de ejemplo por los de
   tu búsqueda real, y ajustá ubicación/modalidad/exclusiones.
5. **(Opcional) Activá el auto-respondedor de preguntas**: ver la sección
   dedicada más abajo. Por defecto viene APAGADO — es lo recomendado, sobre
   todo si esto lo va a usar alguien más (no vos).

## ⚠️ Leer antes de correrlo

- **LinkedIn, Indeed y Glassdoor prohíben la automatización en sus Términos
  de Servicio.** Este bot NO evade CAPTCHAs ni sistemas anti-bot: cuando los
  detecta, se detiene y marca la vacante como "Requiere revisión manual" en
  el Excel para que la completes vos. Aun así, usar automatización en estas
  plataformas conlleva riesgo de suspensión de cuenta. Es tu decisión asumir
  ese riesgo; el bot está diseñado para minimizarlo (pausas largas, sesión
  real, sin bypass de verificaciones), no para eliminarlo.
- El "Easy Apply"/aplicación automática solo funciona en postulaciones de
  1-2 pasos simples (CV + submit), o pasos adicionales que ya tenías
  precargados en tu perfil de LinkedIn. Si la vacante tiene preguntas del
  empleador que no reconoce, formularios largos, o redirige al sitio externo
  de la empresa, el bot NO inventa respuestas: la deja para que la
  completes vos.
- Los selectores CSS de cada scraper (marcados `# AJUSTAR SI CAMBIA`) son un
  punto de partida. Estos sitios cambian su HTML seguido — la primera corrida
  de cada plataforma puede necesitar ajustes. Corré con `headless: false`
  (ya viene así en config.yaml) para ver qué pasa y ajustar si hace falta.
  Actualmente solo LinkedIn viene con selectores validados contra HTML real;
  las demás plataformas (Computrabajo, Bumeran, ZonaJobs) tienen selectores
  de partida sin verificar.

## Instalación (Windows/Linux)

```bash
# 1. Clonar/copiar esta carpeta a tu PC

# 2. Crear entorno virtual
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # Linux

# 3. Instalar dependencias
pip install -r requirements.txt
playwright install chromium

# 4. (Opcional pero recomendado) Setear tu API key de Anthropic para que
#    el bot adapte el CV automáticamente con IA por cada vacante
export ANTHROPIC_API_KEY="tu-api-key"       # Linux/Mac
set ANTHROPIC_API_KEY=tu-api-key            # Windows cmd
$env:ANTHROPIC_API_KEY="tu-api-key"         # Windows PowerShell
```

Si no seteás `ANTHROPIC_API_KEY`, el bot igual funciona: usa el CV base tal
cual, sin adaptar el resumen/skills por vacante.

## Uso

```bash
# Primera vez: recomendado solo buscar, sin aplicar, para revisar que todo
# funcione y ajustar selectores si hace falta
python main.py --solo-buscar

# Correr todo (buscar + generar CVs adaptados + aplicar donde se pueda)
python main.py

# Solo algunas plataformas
python main.py --plataformas computrabajo bumeran zonajobs
```

La primera vez que corra cada plataforma, se abrirá el navegador en la
página de login y el script va a esperar (`ENTER` en la consola) a que
inicies sesión manualmente vos. Las siguientes corridas reutilizan esa
sesión gracias al perfil persistente (`browser_profile/`).

## Estructura del proyecto

```
job-application-bot/
├── config.yaml              # keywords, ubicación, exclusiones, plataformas activas
├── main.py                  # orquestador
├── excel_export.py          # exportador a Excel con hyperlinks
├── data/
│   ├── cv_base_es.json.example   # copiá esto a cv_base_es.json y completalo (gitignoreado)
│   ├── cv_base_en.json.example   # ídem en inglés
│   └── respuestas.yaml.example   # ídem para el auto-respondedor de preguntas
├── cv_generator/
│   ├── template_es.html     # diseño del CV (réplica del original)
│   ├── template_en.html
│   ├── generate_cv.py       # combina cv_base + overlay -> PDF final
│   └── overlay_generator.py # usa Claude para generar el overlay por vacante
├── scrapers/
│   ├── base.py               # interfaz común
│   ├── answer_bank.py        # auto-respondedor de preguntas (opcional)
│   ├── computrabajo.py
│   ├── bumeran.py
│   ├── zonajobs.py
│   ├── linkedin.py
│   ├── indeed.py
│   └── glassdoor.py
└── output/
    ├── postulaciones.xlsx    # resultado final (gitignoreado)
    └── cvs/                  # CVs generados por vacante (gitignoreado)
```

## Ajustar el diseño del CV

Si algo no queda perfecto, todo el diseño está en
`cv_generator/template_es.html` / `template_en.html` (HTML + CSS puro, con
variables CSS para los colores arriba del archivo). Los datos van
en `data/cv_base_es.json` / `cv_base_en.json` (tu copia local, no la
`.example`) — si cambiás de trabajo, sumás una certificación, etc., editás
ahí y se refleja en todos los CVs futuros.

Para previsualizar sin generar el PDF completo, podés abrir directamente
el `.html` que queda guardado junto a cada PDF generado (mismo nombre,
extensión `.html`) en cualquier navegador.

## Auto-respondedor de preguntas de aplicación (opcional, avanzado)

Muchas vacantes de Easy Apply tienen preguntas propias del empleador
("¿Años de experiencia con X?", "¿Pretensión salarial?", "¿Nivel de
inglés?"). Por defecto, el bot **nunca** responde estas preguntas por su
cuenta — quedan siempre para que las completes vos ("Requiere revisión
manual").

Si querés que el bot complete automáticamente las preguntas que ya
sabés que vas a responder siempre igual:

1. Copiá `data/respuestas.yaml.example` a `data/respuestas.yaml`.
2. Completá tus propias respuestas reales (no dejes las de ejemplo).
3. En `config.yaml`, activá:
   ```yaml
   preguntas:
     auto_responder: true
     banco_respuestas: "data/respuestas.yaml"
   ```

**Cómo funciona (y sus límites):**
- El bot compara el texto de cada pregunta contra tus patrones. Si hay
  coincidencia, completa el campo con tu respuesta ya cargada.
- Si una pregunta **no** matchea nada de tu archivo, sigue quedando para
  revisión manual — nunca inventa ni adivina una respuesta nueva.
- Los campos de tipo checkbox/radio y de adjuntar archivo NUNCA se
  auto-completan, por seguridad.
- Para preguntas tipo "¿Cuántos años de experiencia con X?", usá el
  diccionario `experiencia_tecnologias` en vez de escribir un patrón por
  cada herramienta — mucho más rápido de mantener.
- Sos responsable de que las respuestas que cargues sean precisas: el bot
  solo automatiza tipear lo que vos ya decidiste, no genera contenido nuevo.

## Actualizar los parámetros de búsqueda

Todo en `config.yaml`: keywords, ciudades preferidas, modalidad, exclusiones
de empresas/palabras clave, y qué plataformas están activas.

## Contribuir

Los selectores CSS de Computrabajo, Bumeran, ZonaJobs, Indeed y Glassdoor
son un punto de partida sin validar contra HTML real (a diferencia de
LinkedIn, que sí está probado). Si los ajustás y funcionan, un PR es
bienvenido. Si encontrás selectores rotos, un issue con el HTML relevante
(sin datos personales) ayuda mucho a diagnosticarlo rápido.

## Licencia

MIT — ver [LICENSE](LICENSE). Usalo, modificalo, adaptalo a tu carrera o
país libremente.
