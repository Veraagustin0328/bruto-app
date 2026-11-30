import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App.jsx";
import AvisoDespertando from "./componentes/AvisoDespertando";
import { registrarServiceWorker } from "./lib/instalable";
import "./index.css";

registrarServiceWorker();

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <BrowserRouter>
      <App />
      <AvisoDespertando />
    </BrowserRouter>
  </StrictMode>,
);
