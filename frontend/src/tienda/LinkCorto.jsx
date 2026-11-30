import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { tienda } from "../api";
import Logo from "../componentes/Logo";

// /r/:codigoCorto, el link del recibo de WhatsApp. Busca el pedido y pasa a
// /pedido/:codigo (la misma pantalla de siempre), sin dejar esta en el historial
export default function LinkCorto() {
  const { codigoCorto } = useParams();
  const navigate = useNavigate();
  const [error, setError] = useState(null);

  useEffect(() => {
    let vivo = true;
    tienda
      .pedidoCorto(codigoCorto)
      .then((p) => vivo && navigate(`/pedido/${encodeURIComponent(p.codigo)}`, { replace: true }))
      .catch((e) => vivo && setError(e.status === 404 ? "No encontramos ese pedido. Revisá que el link esté completo." : e.message));
    return () => {
      vivo = false;
    };
  }, [codigoCorto, navigate]);

  return (
    <main className="min-h-dvh grid place-items-center p-6 text-center">
      <div className="grid gap-4 justify-items-center max-w-sm">
        <Logo />
        {error ? (
          <>
            <p className="text-naranja font-semibold">{error}</p>
            <Link to="/" className="px-5 py-2.5 rounded-xl bg-naranja font-semibold">
              Ir a la carta
            </Link>
          </>
        ) : (
          <p className="text-tenue animate-pulse">Buscando tu recibo...</p>
        )}
      </div>
    </main>
  );
}
