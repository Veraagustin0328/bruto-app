from datetime import time

from sqlalchemy import Boolean, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

MENSAJE_CERRADO = "La cantina está cerrada. ¡Te esperamos en el próximo turno!"
MENSAJE_PAUSADO = "Estamos a full en la cocina. Pausamos los pedidos un ratito, probá en unos minutos"


class Configuracion(Base):
    # Una sola fila (id = 1) con lo que Renzo cambia desde el panel
    __tablename__ = "configuracion"

    id: Mapped[int] = mapped_column(primary_key=True)

    # El botón de pánico para cuando la cocina está desbordada
    pedidos_pausados: Mapped[bool] = mapped_column(Boolean, default=False)

    mensaje_cerrado: Mapped[str] = mapped_column(String(300), default=MENSAJE_CERRADO)
    mensaje_pausado: Mapped[str] = mapped_column(String(300), default=MENSAJE_PAUSADO)

    # % de descuento para los take away de la app (0 a 50). 0 = sin descuento.
    # Cada pedido guarda el % que usó, así cambiarlo no toca los viejos
    descuento_takeaway_pct: Mapped[int] = mapped_column(Integer, default=0)

    # Hay ticketera en la cocina. Apagada (lo normal por ahora) la cocina trabaja
    # con la pantalla /cocina: no se mandan comandas ni se muestra nada de impresión
    usar_ticketera: Mapped[bool] = mapped_column(Boolean, default=False)


class Turno(Base):
    # Un día puede tener 0, 1 o más turnos (martes 12:00 a 16:00 y 20:00 a 00:30).
    # Si cierra <= abre, el turno pasa la medianoche y termina al día siguiente
    # (nunca después de las 06:00, que es cuando arranca la jornada nueva)
    __tablename__ = "turnos"

    id: Mapped[int] = mapped_column(primary_key=True)
    dia_semana: Mapped[int] = mapped_column(Integer)  # 0 = lunes ... 6 = domingo
    abre: Mapped[time] = mapped_column(Time)
    cierra: Mapped[time] = mapped_column(Time)


class AppDelivery(Base):
    # Cada app de delivery donde está BRUTO (PedidosYa, Rappi...). El botón
    # "Delivery" de la tienda muestra las prendidas. El delivery no pasa por nosotros
    __tablename__ = "apps_delivery"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(40))
    # La tienda de BRUTO en esa app. Vacía hasta que Renzo cargue el link
    url: Mapped[str] = mapped_column(String(500), default="")
    # Apagada = no sale en la tienda (ej: PedidosYa anda mal ese día). Sin url no se puede prender
    activa: Mapped[bool] = mapped_column(Boolean, default=False)
    orden: Mapped[int] = mapped_column(Integer, default=0)
    logo_url: Mapped[str | None] = mapped_column(String(500))  # opcional, https


class Ubicacion(Base):
    # Las canchas (y lo que agregue Renzo: "Quincho", "Barra"...). El cliente
    # elige una en el checkout de comer acá: "Estoy en frente de: Cancha 5"
    __tablename__ = "ubicaciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(40))
    orden: Mapped[int] = mapped_column(Integer, default=0)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)  # apagada = no se ofrece
