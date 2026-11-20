"""Teléfonos argentinos: los dejamos como código de área + número, 10 dígitos.

Acepta lo que escribe la gente: "+54 9 261 555-0142", "0261 15 555 0142",
"261 155 550142", "(011) 15-4444-5555"... y devuelve "2615550142".
"""
import re

MENSAJE = "El teléfono no parece válido: poné la característica y el número, ej: 261 555 0142"


def normalizar(texto: str) -> str:
    """Devuelve los 10 dígitos o tira ValueError con un mensaje para el cliente."""
    d = re.sub(r"\D", "", texto or "")

    # +54 (país) y el 9 de los celulares
    if d.startswith("54") and len(d) >= 12:
        d = d[2:]
        if d.startswith("9"):
            d = d[1:]
    elif d.startswith("9") and len(d) == 11:
        d = d[1:]  # "9 261 555 0142" sin el 54
    # 0 de larga distancia
    if d.startswith("0"):
        d = d[1:]
    # El 15 va después del código de área (que tiene 2, 3 o 4 dígitos).
    # Buenos Aires es 11; el resto arranca con 2 o 3
    if len(d) == 12:
        largos = (2,) if d.startswith("11") else (3, 4)
        for largo in largos:
            if d[largo:largo + 2] == "15":
                d = d[:largo] + d[largo + 2:]
                break

    # Los códigos de área en Argentina arrancan con 1, 2 o 3
    if len(d) != 10 or d[0] not in "123":
        raise ValueError(MENSAJE)
    return d
