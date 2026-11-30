"""Historial de cada cliente (la base para los puntos, que todavía no existen).

Cada vez que un pedido queda pagado o se cancela, se recalcula el cliente de ese
teléfono desde sus pedidos. Recalcular (en vez de sumar y restar) hace que dé
siempre bien aunque se llame dos veces o un pedido pagado se cancele después.
"""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Cliente, EstadoPago, EstadoPedido, ModoPedido, Pedido


def cuenta(p: Pedido) -> bool:
    # Pagado, no cancelado y con teléfono. El mostrador cuenta si dejaron el teléfono
    return bool(p.telefono) and p.estado_pago == EstadoPago.aprobado and p.estado != EstadoPedido.cancelado


def _de_quien(pagados: list[Pedido]) -> tuple[str, str]:
    # El nombre del último pedido de la tienda (tiene nombre y apellido). Si solo
    # compró en el mostrador, el nombre que dio ahí (puede no haber dado ninguno)
    for p in reversed(pagados):
        if p.modo != ModoPedido.mostrador:
            return p.nombre, p.apellido
    for p in reversed(pagados):
        if p.nombre:
            return p.nombre, p.apellido
    return "", ""


def actualizar(db: Session, telefono: str):
    """Recalcula el cliente de este teléfono. No commitea: va en la misma
    transacción que el cambio del pedido."""
    if not telefono:
        return
    db.flush()  # la sesión no hace autoflush: que la consulta vea el cambio de recién
    pagados = [
        p for p in db.scalars(select(Pedido).where(Pedido.telefono == telefono).order_by(Pedido.created_at, Pedido.id))
        if cuenta(p)
    ]
    cliente = db.scalar(select(Cliente).where(Cliente.telefono == telefono))
    if cliente is None and not pagados:
        return

    if cliente is None:
        nombre, apellido = _de_quien(pagados)
        cliente = Cliente(telefono=telefono, nombre=nombre, apellido=apellido)
        try:
            # Si justo otro pedido del mismo teléfono lo creó, uso ese
            with db.begin_nested():
                db.add(cliente)
                db.flush()
        except IntegrityError:
            cliente = db.scalar(select(Cliente).where(Cliente.telefono == telefono))

    ultimo = pagados[-1] if pagados else None
    if ultimo is not None:
        nombre, apellido = _de_quien(pagados)
        # Una venta de mostrador sin nombre no le borra el que ya tenía
        if nombre:
            cliente.nombre, cliente.apellido = nombre, apellido
    cliente.total_gastado = sum((Decimal(p.total) for p in pagados), Decimal(0))
    cliente.cantidad_pedidos = len(pagados)
    cliente.primer_pedido_at = pagados[0].created_at if pagados else None
    cliente.ultimo_pedido_at = ultimo.created_at if ultimo else None


# ---------- la lista para el admin (pestaña Clientes) ----------

ORDENES = ("total", "pedidos", "ultimo", "nombre")


def _sin_tildes(texto: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def _coincide(c: Cliente, buscar: str) -> bool:
    # Por nombre (sin importar tildes ni mayúsculas) o por teléfono (los dígitos, como los escriban)
    texto = _sin_tildes(buscar.strip())
    if not texto:
        return True
    if texto in _sin_tildes(f"{c.nombre} {c.apellido}"):
        return True
    digitos = "".join(ch for ch in buscar if ch.isdigit())
    return len(digitos) >= 3 and (digitos in c.telefono or digitos[-10:] in c.telefono)


def lista(db: Session, buscar: str = "", orden: str = "total") -> list[Cliente]:
    """Los clientes con al menos un pedido que cuenta. Son pocos (uno por teléfono):
    filtro y ordeno en Python, así la búsqueda ignora tildes sin depender de Postgres."""
    todos = [c for c in db.scalars(select(Cliente).where(Cliente.cantidad_pedidos > 0)) if _coincide(c, buscar)]
    claves = {
        "total": lambda c: (-Decimal(c.total_gastado), -c.cantidad_pedidos, _sin_tildes(c.nombre)),
        "pedidos": lambda c: (-c.cantidad_pedidos, -Decimal(c.total_gastado), _sin_tildes(c.nombre)),
        "ultimo": lambda c: (-(c.ultimo_pedido_at.timestamp() if c.ultimo_pedido_at else 0), _sin_tildes(c.nombre)),
        "nombre": lambda c: (_sin_tildes(f"{c.nombre} {c.apellido}".strip()) or "~", c.telefono),
    }
    return sorted(todos, key=claves[orden])


def _fecha(cuando) -> str:
    from datetime import timezone
    from zoneinfo import ZoneInfo

    from app.config import settings

    if cuando is None:
        return ""
    if cuando.tzinfo is None:
        cuando = cuando.replace(tzinfo=timezone.utc)
    return cuando.astimezone(ZoneInfo(settings.zona_horaria)).strftime("%d/%m/%Y %H:%M")


def _numero_excel(valor) -> str:
    # Excel en castellano: coma decimal y sin separador de miles ("29000" o "29000,50")
    v = Decimal(valor or 0).quantize(Decimal("0.01"))
    return f"{v:.2f}".replace(".", ",") if v % 1 else f"{int(v)}"


def a_csv(clientes: list[Cliente]) -> str:
    """CSV para abrir con doble clic en Excel (Argentina): separado por ; y con
    BOM, si no Excel muestra mal las tildes y mete todo en una columna."""
    import csv
    import io

    salida = io.StringIO()
    salida.write("﻿")
    w = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    w.writerow(["Nombre", "Apellido", "Teléfono", "Pedidos", "Total gastado", "Primer pedido", "Último pedido"])
    for c in clientes:
        w.writerow([
            c.nombre, c.apellido, c.telefono, c.cantidad_pedidos, _numero_excel(c.total_gastado),
            _fecha(c.primer_pedido_at), _fecha(c.ultimo_pedido_at),
        ])
    return salida.getvalue()
