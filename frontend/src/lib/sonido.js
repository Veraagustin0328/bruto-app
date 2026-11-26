import { useCallback, useEffect, useRef, useState } from "react";

// El "ding" de pedido nuevo, hecho con Web Audio (sin archivos de sonido).
// Los navegadores no dejan sonar nada hasta que el usuario toca la página,
// así que se habilita con el primer toque o tecla.
//
// habilitado: el audio está andando de verdad. Si el navegador lo vuelve a
// frenar (la tablet se bloqueó, iOS lo cortó) pasa a false y hay que tocar de nuevo.
// soportado: false si el navegador no tiene Web Audio (no va a sonar nunca)
export default function useSonido() {
  const ctx = useRef(null);
  const [habilitado, setHabilitado] = useState(false);
  const [soportado, setSoportado] = useState(true);

  useEffect(() => {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) {
      setSoportado(false);
      return undefined;
    }
    let c;
    try {
      // Si ya tocaron algo en esta pestaña (ej. el login), arranca andando y no hace falta el toque
      c = new Ctx();
    } catch {
      setSoportado(false);
      return undefined;
    }
    ctx.current = c;
    let espera = null;

    function alCambiar() {
      clearTimeout(espera);
      if (c.state === "running") {
        // El aviso de "activar el sonido" se va recién cuando termina el toque:
        // si se fuera en el pointerdown, todo se corre para arriba antes del
        // click y el primer botón que tocan no anda
        espera = setTimeout(() => setHabilitado(true), 350);
      } else {
        setHabilitado(false);
      }
    }
    function habilitar() {
      if (c.state === "running") return;
      try {
        // Algunos Safari viejos no avisan con statechange: miro de nuevo al terminar
        Promise.resolve(c.resume?.()).then(alCambiar, () => {});
      } catch {
        // no quiso: seguimos sin sonido y el aviso queda
      }
    }

    c.addEventListener?.("statechange", alCambiar);
    alCambiar();
    window.addEventListener("pointerdown", habilitar);
    window.addEventListener("keydown", habilitar);
    return () => {
      clearTimeout(espera);
      c.removeEventListener?.("statechange", alCambiar);
      window.removeEventListener("pointerdown", habilitar);
      window.removeEventListener("keydown", habilitar);
      ctx.current = null;
      c.close?.().catch(() => {});
    };
  }, []);

  const sonar = useCallback(() => {
    const c = ctx.current;
    if (!c || c.state !== "running") return;
    // Dos notas cortas y fuertes, para que se escuche con la plancha prendida
    [
      [0, 880],
      [0.18, 1320],
      [0.5, 880],
      [0.68, 1320],
    ].forEach(([cuando, frecuencia]) => {
      const osc = c.createOscillator();
      const vol = c.createGain();
      osc.type = "square";
      osc.frequency.value = frecuencia;
      const t = c.currentTime + cuando;
      vol.gain.setValueAtTime(0.0001, t);
      vol.gain.exponentialRampToValueAtTime(0.25, t + 0.02);
      vol.gain.exponentialRampToValueAtTime(0.0001, t + 0.16);
      osc.connect(vol).connect(c.destination);
      osc.start(t);
      osc.stop(t + 0.18);
    });
  }, []);

  return { sonar, habilitado, soportado };
}
