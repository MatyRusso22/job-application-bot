"""
Banco de respuestas para autocompletar preguntas de aplicación.

Este módulo SOLO entra en juego si en config.yaml está activado
`preguntas.auto_responder: true`. Es una función opcional, pensada para
uso personal (no para la versión "general" del bot que usaría cualquier
persona con otra carrera).

Funcionamiento:
- El usuario carga sus propias respuestas reales en un archivo YAML
  (ej. data/respuestas.yaml), como pares de "patrones de texto de la
  pregunta" -> "mi respuesta real".
- Cuando el bot encuentra un campo obligatorio vacío, compara el texto de
  la pregunta (la label real que muestra LinkedIn) contra esos patrones.
- Si encuentra una coincidencia, completa el campo con la respuesta ya
  cargada por el usuario.
- Si NO encuentra ninguna coincidencia, NO INVENTA NADA: se comporta
  exactamente igual que si el auto-respondedor estuviera apagado, y la
  vacante queda para revisión manual (con la pregunta sin responder
  guardada en el debug, para que el usuario pueda agregarla a su banco
  de respuestas más adelante si quiere).

Esto es distinto de "adivinar": el usuario es quien decide de antemano,
con criterio propio, cuál es la respuesta correcta a cada pregunta
frecuente. El bot solo automatiza tipear esa respuesta ya decidida.
"""

import re
import yaml
from pathlib import Path

PATRONES_PREGUNTA_EXPERIENCIA = [
    "años de experiencia", "years of experience", "work experience",
    "experiencia práctica", "experiencia con", "experiencia en",
]


def cargar_banco_respuestas(path: str) -> dict:
    """
    Carga el banco de respuestas del usuario. Si el archivo no existe,
    devuelve una estructura vacía (auto_responder simplemente no completa
    nada). Estructura esperada del YAML:

    respuestas:
      - patrones: ["nivel de inglés", "english proficiency"]
        tipo: select
        valor: "Professional"

    experiencia_tecnologias:
      python: 3
      aws: 2
      figma: 1
    """
    p = Path(path)
    if not p.exists():
        return {"respuestas": [], "experiencia_tecnologias": {}}
    with open(p, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return {
        "respuestas": data.get("respuestas", []),
        "experiencia_tecnologias": data.get("experiencia_tecnologias", {}),
    }


def buscar_respuesta(pregunta_texto: str, banco: dict):
    """
    Busca en el banco una entrada que matchee el texto de la pregunta.
    Primero prueba los patrones explícitos; si ninguno matchea, prueba el
    diccionario genérico de "tecnología -> años de experiencia" para
    preguntas del tipo "¿Cuántos años de experiencia tenés con X?".
    Devuelve un dict {"tipo": ..., "valor": ...} o None si no hay ninguna
    coincidencia (en cuyo caso el bot NUNCA inventa una respuesta).
    """
    if not pregunta_texto:
        return None
    texto = pregunta_texto.strip().lower()

    for entrada in banco.get("respuestas", []):
        for patron in entrada.get("patrones", []):
            try:
                if re.search(patron, texto, re.IGNORECASE):
                    return entrada
            except re.error:
                # Patrón regex inválido en el archivo del usuario: lo
                # ignoramos en vez de romper toda la corrida.
                continue

    experiencia = banco.get("experiencia_tecnologias", {})
    if experiencia and any(p in texto for p in PATRONES_PREGUNTA_EXPERIENCIA):
        # Ordenamos por longitud descendente para que coincidencias más
        # específicas ganen (ej. "node.js" antes que "js" si ambas existieran).
        for tech, anios in sorted(experiencia.items(), key=lambda kv: -len(str(kv[0]))):
            if str(tech).lower() in texto:
                return {"tipo": "texto", "valor": str(anios)}

    return None
