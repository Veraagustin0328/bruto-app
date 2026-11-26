"""El recibo que le llega al cliente por WhatsApp.

Por ahora la cantina toca "Mandar recibo" y se abre WhatsApp con el chat del
cliente y el texto ya escrito (wa.me). Cuando pasemos a la API de WhatsApp
Business, el texto sale de la misma función (texto_recibo): solo cambia cómo se manda.
"""
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import quote
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import settings
from app.models import EstadoPago, EstadoPedido, MetodoPago, OrigenDescuento, Pedido, TipoDescuento
from app.services.pedidos import PedidoInvalido

NOMBRES_PAGO = {
    MetodoPago.mercadopago: "Mercado Pago",
    MetodoPago.efectivo: "Efectivo",
    MetodoPago.qr: "QR de Mercado Pago",
    MetodoPago.tarjeta: "Tarjeta",
    MetodoPago.transferencia: "Transferencia",
}


class ReciboNoDisponible(PedidoInvalido):
    """No se puede mandar el recibo (sin pagar, sin teléfono, cancelado)."""


def pesos(valor) -> str:
    # 12500 → "$12.500"; con centavos, "$12.500,50" (casi nunca pasa)
    v = Decimal(valor or 0).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    entero, centavos = divmod(abs(v), 1)
    texto = f"{int(entero):,}".replace(",", ".")
    if centavos:
        texto += "," + f"{centavos:.2f}"[2:]
    return f"{'-' if v < 0 else ''}${texto}"


def numero(n: int) -> str:
    # 42 → "#042", como en el panel
    return f"#{n:03d}"


def fecha_hora(cuando: datetime | None) -> str:
    # En la hora de Mendoza. SQLite devuelve las fechas sin zona: son UTC
    if cuando is None:
        cuando = datetime.now(timezone.utc)
    if cuando.tzinfo is None:
        cuando = cuando.replace(tzinfo=timezone.utc)
    return cuando.astimezone(ZoneInfo(settings.zona_horaria)).strftime("%d/%m/%Y %H:%M")


def _texto_opciones(item) -> str:
    partes = [o.nombre_opcion if o.cantidad == 1 else f"{o.cantidad}x {o.nombre_opcion}" for o in item.opciones]
    return f" ({', '.join(partes)})" if partes else ""


def _renglon_descuento(p: Pedido) -> str | None:
    if not p.descuento_monto or Decimal(p.descuento_monto) <= 0:
        return None
    nombre = "Descuento take away" if p.descuento_origen == OrigenDescuento.takeaway else "Descuento"
    if p.descuento_tipo == TipoDescuento.porcentaje:
        pct = Decimal(p.descuento_valor).normalize()
        nombre += f" {pct:f}%".replace(".", ",")
    return f"{nombre}: -{pesos(p.descuento_monto)}"


def link_recibo(p: Pedido) -> str:
    # La pantalla del pedido en la tienda, que hace de recibo
    return f"{settings.frontend_url.rstrip('/')}/pedido/{p.codigo}"


def texto_recibo(p: Pedido) -> str:
    """El texto del recibo, con la *negrita* de WhatsApp. Lo usa el wa.me de
    ahora y lo va a usar la API de WhatsApp después."""
    renglones = [
        "🔥 *BRUTO Food & Grill*",
        f"Pedido *{numero(p.numero)}* · {fecha_hora(p.created_at)}",
        "",
    ]
    for item in p.items:
        subtotal_item = Decimal(item.precio_unitario) * item.cantidad
        renglones.append(f"{item.cantidad}x {item.nombre_producto}{_texto_opciones(item)}: {pesos(subtotal_item)}")
    renglones.append("")
    renglones.append(f"Subtotal: {pesos(p.subtotal)}")
    descuento = _renglon_descuento(p)
    if descuento:
        renglones.append(descuento)
    renglones += [
        f"*Total: {pesos(p.total)}*",
        f"Pago: {NOMBRES_PAGO.get(p.metodo_pago, p.metodo_pago.value)}",
        "",
        f"Tu recibo: {link_recibo(p)}",
        "",
        "¡Gracias! 🙌",
    ]
    return "\n".join(renglones)


def validar(p: Pedido):
    # Solo se manda recibo de algo pagado, que no se canceló, y con teléfono
    if p.estado == EstadoPedido.cancelado:
        raise ReciboNoDisponible("El pedido está cancelado: no hay recibo para mandar")
    if p.estado_pago != EstadoPago.aprobado:
        raise ReciboNoDisponible("El pedido todavía no está pagado. El recibo se manda cuando se cobra")
    if not p.telefono:
        raise ReciboNoDisponible("El pedido no tiene teléfono: no hay a quién mandarle el recibo")


def numero_whatsapp(p: Pedido) -> str:
    # 54 (Argentina) + 9 (celular) + los 10 dígitos que guardamos
    return f"549{p.telefono}"


def link_whatsapp(p: Pedido, texto: str) -> str:
    # quote con safe="" codifica todo: saltos de línea, tildes, emojis, $, *, &...
    return f"https://wa.me/{numero_whatsapp(p)}?text={quote(texto, safe='')}"


def marcar_enviado(db: Session, p: Pedido) -> Pedido:
    """Anota que se tocó el botón (cada vez, así queda la hora del último).
    No sabemos si el mensaje salió: con wa.me lo manda la persona a mano."""
    validar(p)
    p.recibo_enviado_at = datetime.now(timezone.utc)
    db.commit()
    return p


def recibo_whatsapp(p: Pedido) -> dict:
    """Lo que devuelve el endpoint: el texto y el wa.me ya armado."""
    validar(p)
    texto = texto_recibo(p)
    return {
        "texto": texto,
        "link_recibo": link_recibo(p),
        "telefono": numero_whatsapp(p),
        "link_whatsapp": link_whatsapp(p, texto),
    }
