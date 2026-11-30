import { useEffect, useMemo, useRef, useState } from "react";
import { clientes as api } from "../api";
import { claseInput } from "../componentes/Controles";
import { fecha, precio, telefono } from "../lib/formato";
import { Avisos, Boton, Esqueleto, Titulo, useAvisos } from "./comunes";
import Marco from "./Marco";

// Clientes (solo admin): quién compró, cuánto y cuándo. Cuenta los pedidos
// pagados con teléfono, de la app y del mostrador. Es la base para los puntos,
// que todavía no existen

const ORDENES = [
  { valor: "total", texto: "Más gastaron" },
  { valor: "pedidos", texto: "Más pedidos" },
  { valor: "ultimo", texto: "Último pedido" },
  { valor: "nombre", texto: "Nombre (A-Z)" },
];

// "26/11/26" en la hora de Mendoza
function dia(iso) {
  if (!iso) return "—";
  return fecha(iso).toLocaleDateString("es-AR", { day: "2-digit", month: "2-digit", year: "2-digit", timeZone: "America/Argentina/Mendoza" });
}

function nombreDe(c) {
  return `${c.nombre} ${c.apellido}`.trim() || "Sin nombre";
}

// Así el navegador baja el archivo con su nombre
function bajar(archivo, nombre) {
  const url = URL.createObjectURL(archivo);
  const a = document.createElement("a");
  a.href = url;
  a.download = nombre;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function Clientes({ sesion }) {
  const [buscar, setBuscar] = useState("");
  const [orden, setOrden] = useState("total");
  const [lista, setLista] = useState(null);
  const [error, setError] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [bajando, setBajando] = useState(false);
  const { avisos, avisar } = useAvisos();
  const pedido = useRef(0); // si escriben rápido, solo vale la última respuesta

  useEffect(() => {
    const n = ++pedido.current;
    setCargando(true);
    const t = setTimeout(() => {
      api
        .lista(buscar, orden)
        .then((r) => {
          if (n !== pedido.current) return;
          setLista(r);
          setError(null);
        })
        .catch((e) => n === pedido.current && setError(e.message))
        .finally(() => n === pedido.current && setCargando(false));
    }, buscar ? 250 : 0);
    return () => clearTimeout(t);
  }, [buscar, orden]);

  const totales = useMemo(
    () => ({
      gastado: (lista || []).reduce((s, c) => s + Number(c.total_gastado), 0),
      pedidos: (lista || []).reduce((s, c) => s + c.cantidad_pedidos, 0),
    }),
    [lista],
  );

  async function exportar() {
    setBajando(true);
    try {
      const { archivo, nombre } = await api.csv(buscar, orden);
      bajar(archivo, nombre);
      avisar("CSV bajado. Se abre con Excel o Google Sheets");
    } catch (e) {
      avisar(e.message, "alerta");
    } finally {
      setBajando(false);
    }
  }

  return (
    <Marco sesion={sesion}>
      <Titulo
        bajada="Los que compraron con su teléfono (app y mostrador), con lo que llevan gastado. Cuentan los pedidos pagados y no cancelados. Es la base para el sistema de puntos."
        derecha={
          <Boton grande secundario disabled={bajando || !lista?.length} onClick={exportar}>
            {bajando ? "Bajando..." : `Exportar CSV${lista?.length ? ` (${lista.length})` : ""}`}
          </Boton>
        }
      >
        Clientes
      </Titulo>

      <div className="px-4 md:px-6 pt-4 pb-24 grid gap-4">
        <div className="flex flex-wrap gap-2.5 items-end">
          <label className="grid gap-1 flex-1 min-w-[220px] max-w-md">
            <span className="text-tenue text-[12.5px]">Buscar</span>
            <input
              type="search"
              className={claseInput}
              placeholder="Nombre o teléfono"
              value={buscar}
              onChange={(e) => setBuscar(e.target.value)}
              aria-label="Buscar por nombre o teléfono"
            />
          </label>
          <label className="grid gap-1">
            <span className="text-tenue text-[12.5px]">Ordenar por</span>
            <select className={`${claseInput} w-auto`} value={orden} onChange={(e) => setOrden(e.target.value)}>
              {ORDENES.map((o) => (
                <option key={o.valor} value={o.valor}>
                  {o.texto}
                </option>
              ))}
            </select>
          </label>
        </div>

        {lista && lista.length > 0 && (
          <p className="text-tenue text-[13px] num">
            {lista.length} {lista.length === 1 ? "cliente" : "clientes"} · {totales.pedidos} pedidos ·{" "}
            <b className="text-ok">{precio(totales.gastado)}</b>
            {buscar.trim() && " (con la búsqueda)"}
          </p>
        )}

        {error ? (
          <p role="alert" className="text-naranja text-sm">
            No pudimos traer los clientes: {error}
          </p>
        ) : !lista ? (
          <Esqueleto alto="h-64" />
        ) : lista.length === 0 ? (
          <p className="text-tenue text-sm px-1 py-10 text-center border border-dashed border-gris rounded-2xl">
            {buscar.trim() ? "Nadie coincide con la búsqueda." : "Todavía no hay clientes: aparecen cuando se cobra un pedido con teléfono."}
          </p>
        ) : (
          <div className={`transition-opacity ${cargando ? "opacity-60" : ""}`}>
            {/* Compu: tabla */}
            <table className="hidden md:table w-full text-[14px] bg-negro border border-gris rounded-2xl overflow-hidden">
              <thead>
                <tr className="text-left text-tenue text-[12px] border-b border-gris">
                  <th className="font-medium px-4 py-2.5">Nombre</th>
                  <th className="font-medium px-4 py-2.5">Teléfono</th>
                  <th className="font-medium px-4 py-2.5 text-right">Pedidos</th>
                  <th className="font-medium px-4 py-2.5 text-right">Total gastado</th>
                  <th className="font-medium px-4 py-2.5 text-right">Último pedido</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gris">
                {lista.map((c) => (
                  <tr key={c.id}>
                    <td className="px-4 py-2.5 font-semibold">{nombreDe(c)}</td>
                    <td className="px-4 py-2.5 num">
                      <a href={`tel:${c.telefono}`} className="hover:underline underline-offset-2">
                        {telefono(c.telefono)}
                      </a>
                    </td>
                    <td className="px-4 py-2.5 text-right num">{c.cantidad_pedidos}</td>
                    <td className="px-4 py-2.5 text-right num font-semibold text-ok">{precio(c.total_gastado)}</td>
                    <td className="px-4 py-2.5 text-right num text-tenue">{dia(c.ultimo_pedido_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* Celu: una tarjeta por cliente */}
            <ul className="md:hidden grid gap-2">
              {lista.map((c) => (
                <li key={c.id} className="bg-negro border border-gris rounded-xl px-3.5 py-2.5 grid grid-cols-[1fr_auto] gap-x-3 gap-y-0.5 items-baseline">
                  <b className="truncate">{nombreDe(c)}</b>
                  <b className="num text-ok">{precio(c.total_gastado)}</b>
                  <a href={`tel:${c.telefono}`} className="text-tenue text-[13px] num">
                    {telefono(c.telefono)}
                  </a>
                  <small className="text-tenue text-[12.5px] num text-right">
                    {c.cantidad_pedidos} {c.cantidad_pedidos === 1 ? "pedido" : "pedidos"} · últ. {dia(c.ultimo_pedido_at)}
                  </small>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <Avisos avisos={avisos} />
    </Marco>
  );
}
