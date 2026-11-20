// Lo mismo que hace el backend (app/telefono.py): deja código de área + número,
// 10 dígitos. Acepta +54 9, el 0 y el 15. Devuelve null si no se entiende.
// Es solo para avisar en el formulario: el que vale es el del backend
export function normalizarTelefono(texto) {
  let d = String(texto || "").replace(/\D/g, "");
  if (d.startsWith("54") && d.length >= 12) {
    d = d.slice(2);
    if (d.startsWith("9")) d = d.slice(1);
  } else if (d.startsWith("9") && d.length === 11) {
    d = d.slice(1);
  }
  if (d.startsWith("0")) d = d.slice(1);
  if (d.length === 12) {
    const largos = d.startsWith("11") ? [2] : [3, 4];
    for (const largo of largos) {
      if (d.slice(largo, largo + 2) === "15") {
        d = d.slice(0, largo) + d.slice(largo + 2);
        break;
      }
    }
  }
  return d.length === 10 && "123".includes(d[0]) ? d : null;
}

export const ERROR_TELEFONO = "Revisá el teléfono: poné la característica y el número, ej: 261 555 0142";
