"""
Generador automático de overlays para el CV, usando la API de Claude.

Toma la descripción de una vacante + los datos base del CV, y le pide a
Claude que genere un overlay JSON (resumen reescrito, orden de habilidades
priorizado, tecnologías destacadas, bullets de experiencia re-enfatizados)
que haga que el CV se acople lo mejor posible a esa vacante puntual,
SIN inventar experiencia, tecnologías o logros que el candidato no tiene.

Requiere la variable de entorno ANTHROPIC_API_KEY.
"""

import os
import json
import anthropic

MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT = """Sos un asistente que adapta un CV existente a una vacante específica.

REGLAS ESTRICTAS (no negociables):
1. NUNCA inventes experiencia, tecnologías, certificaciones, años, títulos o
   logros que no estén en los datos base del CV. Solo podés REORDENAR,
   RE-ENFATIZAR o REDACTAR DE OTRA FORMA lo que ya existe.
2. El resumen adaptado debe seguir siendo honesto y verificable contra los
   datos base.
3. Los bullets de experiencia reescritos deben describir las MISMAS tareas
   reales, solo con otro énfasis/redacción según lo que pide la vacante.
4. Si la vacante pide algo que el candidato no tiene, NO lo agregues.

Devolvé ÚNICAMENTE un JSON válido (sin texto adicional, sin markdown, sin
```) con esta estructura exacta:
{
  "resumen": ["párrafo 1", "párrafo 2"],
  "orden_habilidades": ["habilidad tal cual aparece en el CV base", ...],
  "tecnologias_destacadas": ["tecnología tal cual aparece en el CV base", ...],
  "experiencia_overrides": [
    {"id": "id_de_la_experiencia_en_el_cv_base", "bullets": ["bullet 1", "bullet 2"]}
  ]
}
"""


def generar_overlay(cv_base: dict, descripcion_vacante: str, titulo_vacante: str) -> dict:
    client = anthropic.Anthropic()  # usa ANTHROPIC_API_KEY del entorno

    user_prompt = f"""DATOS BASE DEL CV (fuente de verdad, no inventar nada fuera de esto):
{json.dumps(cv_base, ensure_ascii=False, indent=2)}

VACANTE A LA QUE SE QUIERE APLICAR:
Título: {titulo_vacante}
Descripción completa:
{descripcion_vacante}

Generá el overlay JSON adaptando el CV a esta vacante, siguiendo las reglas del sistema."""

    response = client.messages.create(
        model=MODEL,
        max_tokens=1500,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )

    text = "".join(block.text for block in response.content if block.type == "text")
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]

    try:
        overlay = json.loads(text)
    except json.JSONDecodeError as e:
        print(f"[overlay_generator] No se pudo parsear el JSON de Claude: {e}")
        print(f"Respuesta cruda: {text[:500]}")
        return {}

    return _validar_overlay_contra_base(overlay, cv_base)


def _validar_overlay_contra_base(overlay: dict, cv_base: dict) -> dict:
    """
    Chequeo de seguridad extra: descarta cualquier habilidad/tecnología del
    overlay que no exista literalmente en el CV base, por si el modelo se
    desvió de las instrucciones.
    """
    habilidades_validas = set(cv_base.get("habilidades", []))
    tecnologias_validas = set(cv_base.get("tecnologias", []))
    ids_validos = {e["id"] for e in cv_base.get("experiencia", [])}

    if "orden_habilidades" in overlay:
        overlay["orden_habilidades"] = [
            h for h in overlay["orden_habilidades"] if h in habilidades_validas
        ]
    if "tecnologias_destacadas" in overlay:
        overlay["tecnologias_destacadas"] = [
            t for t in overlay["tecnologias_destacadas"] if t in tecnologias_validas
        ]
    if "experiencia_overrides" in overlay:
        overlay["experiencia_overrides"] = [
            o for o in overlay["experiencia_overrides"] if o.get("id") in ids_validos
        ]

    return overlay


if __name__ == "__main__":
    # Prueba con una vacante de ejemplo (requiere ANTHROPIC_API_KEY seteada
    # y que ya hayas completado data/cv_base_es.json con tus datos reales)
    with open("data/cv_base_es.json", encoding="utf-8") as f:
        cv_base = json.load(f)

    descripcion_ejemplo = """Buscamos incorporar un profesional para sumarse a
    nuestro equipo. Requisitos: experiencia comprobable en el área, buena
    comunicación y capacidad de trabajar en equipos multidisciplinarios."""

    if os.environ.get("ANTHROPIC_API_KEY"):
        overlay = generar_overlay(cv_base, descripcion_ejemplo, "Puesto de ejemplo")
        print(json.dumps(overlay, ensure_ascii=False, indent=2))
    else:
        print("Seteá ANTHROPIC_API_KEY para probar este script.")
