"""
Arma el texto de la comanda, como la de docs/BRUTO-pantallas.html.
48 caracteres de ancho: papel de 80 mm con la letra normal de las ticketeras.

Devuelve una lista de renglones (Renglon), cada uno con su estilo,
así la impresora de verdad puede poner negrita, letra grande o invertida
y la "impresora" de consola lo muestra como texto.
"""
import textwrap
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

ANCHO = 48

# Mendoza es UTC-3 todo el año (Argentina no cambia la hora)
MENDOZA = timezone(timedelta(hours=-3))


@dataclass
class Renglon:
    texto: str
    negrita: bool = False
    grande: bool = False  # doble alto y ancho en la ticketera
    invertido: bool = False  # blanco sobre negro (la ubicación)
    centrado: bool = False


def precio(n) -> str:
    # 29000 → "$29.000"
    return "$" + f"{round(float(n)):,}".replace(",", ".")


def fecha_local(iso: str) -> datetime:
    # El backend manda la fecha con zona; si viene sin zona es UTC
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(MENDOZA)


def telefono(t: str) -> str:
    d = "".join(c for c in (t or "") if c.isdigit())
    return f"{d[:3]} {d[3:6]} {d[6:]}" if len(d) == 10 else d


def partir(texto: str, ancho: int = ANCHO, sangria: str = "") -> list[str]:
    return textwrap.wrap(texto, width=ancho, initial_indent=sangria, subsequent_indent=sangria) or [sangria]


def separador() -> Renglon:
    return Renglon("-" * ANCHO)


# Cómo se pagó, como lo lee la cantina
METODOS = {
    "mercadopago": "Mercado Pago",
    "efectivo": "Efectivo",
    "qr": "QR Mercado Pago",
    "tarjeta": "Tarjeta",
    "transferencia": "Transferencia",
}


def grande_invertido(texto: str) -> list[Renglon]:
    # En negro y bien grande. En letra grande entran la mitad de caracteres por renglón
    return [Renglon(linea, negrita=True, grande=True, invertido=True, centrado=True) for linea in partir(texto.upper(), ANCHO // 2)]


def texto_descuento(pedido: dict) -> str:
    # "10% take away", "$2.000 amigo de Renzo"
    if pedido.get("descuento_tipo") == "porcentaje":
        cuanto = f"{float(pedido['descuento_valor']):g}%"
    else:
        cuanto = precio(pedido.get("descuento_valor") or pedido["descuento_monto"])
    motivo = "take away" if pedido.get("descuento_origen") == "takeaway" else (pedido.get("descuento_motivo") or "")
    return f"{cuanto} {motivo}".strip()


def renglon_precio(izq: str, monto: str, negrita: bool = False) -> Renglon:
    izq = izq[: ANCHO - len(monto) - 1]
    return Renglon(izq + monto.rjust(ANCHO - len(izq)), negrita=negrita)


def armar_comanda(pedido: dict) -> list[Renglon]:
    r: list[Renglon] = []
    pagado = pedido["estado_pago"] == "aprobado"
    metodo = METODOS.get(pedido["metodo_pago"], pedido["metodo_pago"])

    r.append(Renglon("BRUTO · FOOD & GRILL", negrita=True, centrado=True))
    cuando = fecha_local(pedido["created_at"]).strftime("%d/%m %H:%M")
    r.append(Renglon(f"{cuando} · {metodo}", centrado=True))
    r.append(separador())

    # Arriba de todo, en negro y bien grande, adónde va: lo primero que mira
    # el que sale con la bandeja
    if pedido["modo"] == "comer_adentro":
        r.extend(grande_invertido(f"FRENTE A {pedido.get('ubicacion') or ''}"))
    elif pedido["modo"] == "mostrador":
        # Venta en la caja: el nombre (si lo dio) bien grande, para cantarlo
        r.append(Renglon("MOSTRADOR", negrita=True, invertido=True, centrado=True))
        if pedido.get("nombre"):
            r.extend(grande_invertido(pedido["nombre"]))
    else:
        r.extend(grande_invertido("TAKE AWAY"))
    r.append(Renglon(f"COMANDA #{pedido['numero']:03d}", negrita=True, grande=True, centrado=True))

    nombre = f"{pedido.get('nombre') or ''} {pedido.get('apellido') or ''}".strip()
    if nombre and pedido["modo"] != "mostrador":
        r.append(Renglon(nombre))
    if pedido.get("telefono"):
        r.append(Renglon(f"Tel {telefono(pedido['telefono'])}"))
    r.append(separador())

    for item in pedido["items"]:
        nombre = item["nombre_producto"].upper()
        extras = []
        for op in item["opciones"]:
            # El tamaño va pegado al nombre: "ANIMAL DOBLE", como la maqueta
            if op["nombre_grupo"].lower().startswith("tama"):
                nombre += f" {op['nombre_opcion'].upper()}"
            else:
                cant = f"{op['cantidad']}x " if op["cantidad"] > 1 else ""
                extras.append(f"+ {cant}{op['nombre_opcion']}")
        for linea in partir(f"{item['cantidad']}x {nombre}", ANCHO // 2):
            r.append(Renglon(linea, negrita=True, grande=True))
        for extra in extras:
            r.extend(Renglon(l) for l in partir(extra, sangria="   "))
        if item.get("nota"):
            r.extend(Renglon(l, negrita=True) for l in partir(f"** {item['nota'].upper()} **", sangria="   "))
    if pedido.get("notas"):
        r.append(Renglon(""))
        r.extend(Renglon(l, negrita=True) for l in partir(f"NOTA: {pedido['notas'].upper()}"))

    r.append(separador())
    # Si tuvo descuento, que se vea de dónde sale el total
    if float(pedido.get("descuento_monto") or 0) > 0:
        r.append(renglon_precio("Subtotal", precio(pedido.get("subtotal") or 0)))
        r.append(renglon_precio(f"Descuento {texto_descuento(pedido)}", f"-{precio(pedido['descuento_monto'])}", negrita=True))
        if pedido.get("descuento_por"):
            r.append(Renglon(f"  (lo hizo {pedido['descuento_por']})"))
    r.append(renglon_precio("PAGADO" if pagado else "COBRAR", precio(pedido["total"]), negrita=True))
    return r


def como_texto(renglones: list[Renglon]) -> str:
    """La comanda en texto plano de 48 columnas (para la consola y el archivo)."""
    salida = []
    for rg in renglones:
        texto = rg.texto
        if rg.centrado:
            texto = texto.center(ANCHO)
        if rg.invertido:
            # En texto no hay fondo negro: lo marco con bloques a los costados
            texto = "█" + texto.strip().center(ANCHO - 2) + "█"
        salida.append(texto[:ANCHO].rstrip())
    return "\n".join(salida)
