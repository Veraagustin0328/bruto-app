import { useEffect } from "react";
import { useLocation } from "react-router-dom";

// Para "Agregar a pantalla de inicio" (PWA). Hay tres manifests en public/:
// - /cocina → cocina.webmanifest: abre directo en la cocina, pantalla completa y acostada
// - /panel... → panel.webmanifest: abre en el panel, pantalla completa
// - el resto (la tienda) → manifest.webmanifest: abre la carta
// Así la tablet de la cocina instala "BRUTO Cocina" y el celu de un cliente, la tienda

export function manifestDe(pathname) {
  if (pathname.startsWith("/cocina")) return "/cocina.webmanifest";
  if (pathname.startsWith("/panel")) return "/panel.webmanifest";
  return "/manifest.webmanifest";
}

export function useManifestSegunPantalla() {
  const { pathname } = useLocation();
  useEffect(() => {
    const link = document.querySelector('link[rel="manifest"]');
    const href = manifestDe(pathname);
    if (link && link.getAttribute("href") !== href) link.setAttribute("href", href);
  }, [pathname]);
}

// El service worker solo cachea archivos estáticos (ver public/sw.js). En
// desarrollo no lo registro: con Vite cambiando archivos todo el tiempo, molesta
export function registrarServiceWorker() {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {
      // Sin service worker la app anda igual (solo no se puede instalar en algunos navegadores)
    });
  });
}
