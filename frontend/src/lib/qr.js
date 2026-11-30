import qrcode from "qrcode-generator";

// Un QR armado acá mismo, sin servicios de afuera. Devuelve el "d" de un <path>
// SVG (un cuadradito por módulo) y el tamaño con el margen blanco incluido.
// Nivel M: aguanta ~15% de daño (un cartel doblado o con una mancha)
export function armarQR(texto, margen = 4) {
  const qr = qrcode(0, "M"); // 0 = el tamaño lo elige solo según el texto
  qr.addData(texto);
  qr.make();
  const n = qr.getModuleCount();
  let d = "";
  for (let fila = 0; fila < n; fila++) {
    for (let col = 0; col < n; col++) {
      if (qr.isDark(fila, col)) d += `M${col + margen} ${fila + margen}h1v1h-1z`;
    }
  }
  return { d, tamanio: n + margen * 2 };
}
