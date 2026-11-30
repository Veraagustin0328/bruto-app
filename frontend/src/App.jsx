import { Link, Route, Routes } from "react-router-dom";
import { useManifestSegunPantalla } from "./lib/instalable";
import Tienda from "./tienda/Tienda";
import { CarritoProvider } from "./tienda/carrito";
import Seguimiento from "./tienda/Seguimiento";
import LinkCorto from "./tienda/LinkCorto";
import Login from "./panel/Login";
import Panel from "./panel/Panel";
import Cocina from "./panel/Cocina";
import CartaPrecios from "./panel/carta/CartaPrecios";
import Configuracion from "./panel/Configuracion";
import Usuarios from "./panel/Usuarios";
import Caja from "./panel/Caja";
import Mostrador from "./panel/Mostrador";
import CartelesQR from "./panel/CartelesQR";
import Clientes from "./panel/Clientes";
import { RutaProtegida } from "./panel/sesion";

function NoExiste() {
  return (
    <main className="min-h-dvh grid place-items-center p-6 text-center">
      <div className="grid gap-4 justify-items-center">
        <h1 className="text-5xl text-naranja">No existe esta página</h1>
        <Link to="/" className="px-5 py-2.5 rounded-xl bg-naranja font-semibold">
          Ir a la carta
        </Link>
      </div>
    </main>
  );
}

// Cada pantalla del panel con su control de sesión y rol (ver PANTALLAS en sesion.jsx)
function Protegida({ ruta, children }) {
  return <RutaProtegida ruta={ruta}>{children}</RutaProtegida>;
}

export default function App() {
  useManifestSegunPantalla();
  return (
    <Routes>
      <Route
        path="/"
        element={
          <CarritoProvider>
            <Tienda />
          </CarritoProvider>
        }
      />
      <Route path="/pedido/:codigo" element={<Seguimiento />} />
      {/* El link corto que va en el recibo de WhatsApp */}
      <Route path="/r/:codigoCorto" element={<LinkCorto />} />
      <Route path="/panel/login" element={<Login />} />
      <Route path="/panel" element={<Protegida ruta="/panel">{(s) => <Panel sesion={s} />}</Protegida>} />
      <Route path="/cocina" element={<Protegida ruta="/cocina">{(s) => <Cocina sesion={s} />}</Protegida>} />
      <Route
        path="/panel/carta"
        element={<Protegida ruta="/panel/carta">{(s) => <CartaPrecios sesion={s} />}</Protegida>}
      />
      <Route path="/panel/caja" element={<Protegida ruta="/panel/caja">{(s) => <Caja sesion={s} />}</Protegida>} />
      <Route
        path="/panel/mostrador"
        element={<Protegida ruta="/panel/mostrador">{(s) => <Mostrador sesion={s} />}</Protegida>}
      />
      <Route
        path="/panel/config"
        element={<Protegida ruta="/panel/config">{(s) => <Configuracion sesion={s} />}</Protegida>}
      />
      <Route
        path="/panel/usuarios"
        element={<Protegida ruta="/panel/usuarios">{(s) => <Usuarios sesion={s} />}</Protegida>}
      />
      <Route path="/panel/clientes" element={<Protegida ruta="/panel/clientes">{(s) => <Clientes sesion={s} />}</Protegida>} />
      <Route path="/panel/qr" element={<Protegida ruta="/panel/qr">{(s) => <CartelesQR sesion={s} />}</Protegida>} />
      <Route path="*" element={<NoExiste />} />
    </Routes>
  );
}
