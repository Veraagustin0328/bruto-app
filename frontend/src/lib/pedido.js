// Nombres para mostrar de los modos y los medios de pago de un pedido

export const NOMBRE_MODO = {
  comer_adentro: "Comer adentro",
  take_away: "Take away",
  mostrador: "Mostrador",
};

export const NOMBRE_METODO = {
  efectivo: "Efectivo",
  mercadopago: "Mercado Pago",
  qr: "QR Mercado Pago",
  tarjeta: "Tarjeta",
  transferencia: "Transferencia",
};

// El cartelito de cada modo en el panel (comer adentro naranja, take away con
// borde, mostrador blanco), así se distinguen de un vistazo
export const CLASE_MODO = {
  comer_adentro: "bg-naranja text-white",
  take_away: "border border-texto",
  mostrador: "bg-texto text-negro",
};
