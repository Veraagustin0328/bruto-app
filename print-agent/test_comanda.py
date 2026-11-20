"""Tests de la comanda (tarea 4, paso 10). Se corren con el pytest del backend:

    cd C:\\Users\\veraa\\bruto-app\\print-agent
    ..\\backend\\venv\\Scripts\\python.exe -m pytest -q
"""
from comanda import ANCHO, armar_comanda, como_texto


def pedido(**cambios):
    base = {
        "id": 1, "numero": 5, "modo": "comer_adentro", "ubicacion": "Cancha 5",
        "nombre": "Juan", "apellido": "Pérez", "telefono": "2615550142",
        "metodo_pago": "efectivo", "estado_pago": "pendiente", "estado": "recibido",
        "subtotal": 20000, "total": 20000, "descuento_tipo": None, "descuento_valor": None,
        "descuento_monto": 0, "descuento_origen": None, "descuento_motivo": None, "descuento_por": None,
        "notas": None, "created_at": "2026-11-20T23:45:00+00:00",
        "items": [{"nombre_producto": "Animal", "precio_unitario": 20000, "cantidad": 1, "nota": None,
                   "opciones": [{"nombre_grupo": "Tamaño", "nombre_opcion": "Doble", "precio_extra": 4000, "cantidad": 1}]}],
    }
    base.update(cambios)
    return base


def textos(renglones):
    return [r.texto.strip() for r in renglones]


def test_comer_aca_frente_a_la_cancha_arriba_y_grande():
    r = armar_comanda(pedido())
    # Después del encabezado (marca, fecha, separador) lo primero es la ubicación
    assert r[3].texto == "FRENTE A CANCHA 5"
    assert r[3].grande and r[3].invertido and r[3].negrita
    assert "COMANDA #005" in textos(r)
    assert "COMER ADENTRO" not in textos(r)


def test_ubicacion_larga_se_parte_en_grande():
    r = armar_comanda(pedido(ubicacion="Cancha techada del fondo"))
    grandes = [x.texto for x in r if x.grande and x.invertido]
    assert grandes[0].startswith("FRENTE A") and len(grandes) == 2
    assert all(len(t) <= ANCHO // 2 for t in grandes)


def test_take_away():
    r = armar_comanda(pedido(modo="take_away", ubicacion=None))
    assert r[3].texto == "TAKE AWAY" and r[3].grande and r[3].invertido


def test_mostrador_sigue_igual():
    r = armar_comanda(pedido(modo="mostrador", ubicacion=None, nombre="Lucas", apellido="", telefono=""))
    assert r[3].texto == "MOSTRADOR" and r[4].texto == "LUCAS" and r[4].grande


def test_sin_descuento_no_hay_subtotal():
    texto = como_texto(armar_comanda(pedido()))
    assert "Subtotal" not in texto and "Descuento" not in texto
    assert texto.splitlines()[-1] == "COBRAR" + "$20.000".rjust(ANCHO - len("COBRAR"))


def test_descuento_take_away():
    p = pedido(modo="take_away", ubicacion=None, estado_pago="aprobado", metodo_pago="mercadopago",
               total=18000, descuento_tipo="porcentaje", descuento_valor=10, descuento_monto=2000, descuento_origen="takeaway")
    lineas = como_texto(armar_comanda(p)).splitlines()
    assert lineas[-3] == "Subtotal" + "$20.000".rjust(ANCHO - len("Subtotal"))
    assert lineas[-2] == "Descuento 10% take away" + "-$2.000".rjust(ANCHO - len("Descuento 10% take away"))
    assert lineas[-1].startswith("PAGADO") and lineas[-1].endswith("$18.000")


def test_descuento_mostrador_con_motivo_y_quien():
    p = pedido(modo="mostrador", ubicacion=None, nombre="", apellido="", telefono="", estado_pago="aprobado",
               total=18000, descuento_tipo="monto", descuento_valor=2000, descuento_monto=2000,
               descuento_origen="mostrador", descuento_motivo="amigo de Renzo", descuento_por="Lucas")
    texto = como_texto(armar_comanda(p))
    assert "Descuento $2.000 amigo de Renzo" in texto and "-$2.000" in texto
    assert "(lo hizo Lucas)" in texto
    assert all(len(l) <= ANCHO for l in texto.splitlines())


def test_motivo_larguisimo_no_se_pasa_del_ancho():
    p = pedido(total=19000, descuento_tipo="monto", descuento_valor=1000, descuento_monto=1000,
               descuento_origen="mostrador", descuento_motivo="x" * 120)
    assert all(len(l) <= ANCHO for l in como_texto(armar_comanda(p)).splitlines())


def test_porcentaje_con_decimales():
    p = pedido(total=18500, descuento_tipo="porcentaje", descuento_valor=7.5, descuento_monto=1500, descuento_origen="mostrador")
    assert "Descuento 7.5%" in como_texto(armar_comanda(p))
