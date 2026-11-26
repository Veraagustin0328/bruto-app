import { useEffect, useRef, useState } from "react";

// WebSocket que se mantiene vivo solo:
// - manda "ping" cada 25 s (el backend contesta "pong")
// - si en 10 s no contestó nada, lo da por caído y reconecta (cuando el wifi
//   se corta de golpe, el navegador puede tardar minutos en darse cuenta solo)
// - si el navegador avisa que se quedó sin internet, también lo da por caído
// - si se corta, reconecta esperando 1, 2, 4... hasta 15 s
// - si el backend lo cierra por permiso (código 1008), no insiste y avisa con onRechazo
//
// url: null para no conectar. onMensaje recibe el JSON ya parseado.
// onReconecta se llama cada vez que vuelve a conectar después de un corte,
// para traer de nuevo lo que se pudo haber perdido mientras tanto.
// onFallo se llama cuando un intento se cae sin llegar a conectar. Ojo: si el
// backend rechaza el token antes de aceptar, el navegador ve un corte común
// (1006, no 1008), así que el panel usa esto para chequear si venció la sesión

const PING_MS = 25000;
const SIN_RESPUESTA_MS = 10000;

export default function useSocket(url, { onMensaje, onRechazo, onReconecta, onFallo } = {}) {
  const [conectado, setConectado] = useState(false);
  const callbacks = useRef({ onMensaje, onRechazo, onReconecta, onFallo });
  callbacks.current = { onMensaje, onRechazo, onReconecta, onFallo };

  useEffect(() => {
    if (!url) return undefined;

    let socket = null;
    let ping = null;
    let vigia = null; // espera la respuesta del ping
    let reintento = null;
    let espera = 1000;
    let cortado = false; // ya se había conectado alguna vez y se cayó
    let terminado = false;

    function parar() {
      clearInterval(ping);
      clearTimeout(vigia);
    }

    function reintentar() {
      clearTimeout(reintento);
      reintento = setTimeout(conectar, espera);
      espera = Math.min(espera * 2, 15000);
    }

    // Se cerró (o lo doy por muerto): aviso y reconecto
    function alCerrar(code, abrio) {
      parar();
      setConectado(false);
      if (terminado) return;
      if (code === 1008) {
        callbacks.current.onRechazo?.();
        return;
      }
      cortado = true;
      if (!abrio) callbacks.current.onFallo?.();
      reintentar();
    }

    function conectar() {
      const s = new WebSocket(url);
      socket = s;
      let abrio = false;

      // No contesta: lo suelto sin esperar el cierre (que con el wifi muerto puede no llegar nunca)
      function darPorCaido() {
        if (socket !== s) return;
        s.onclose = null;
        s.onmessage = null;
        try {
          s.close();
        } catch {
          // ya estaba cerrado
        }
        socket = null;
        alCerrar(1006, abrio);
      }
      s.darPorCaido = darPorCaido;

      s.onopen = () => {
        abrio = true;
        setConectado(true);
        espera = 1000;
        if (cortado) callbacks.current.onReconecta?.();
        ping = setInterval(() => {
          if (s.readyState !== WebSocket.OPEN) return;
          s.send("ping");
          clearTimeout(vigia);
          vigia = setTimeout(darPorCaido, SIN_RESPUESTA_MS);
        }, PING_MS);
      };

      s.onmessage = (e) => {
        clearTimeout(vigia); // contestó algo: está vivo
        if (e.data === "pong") return;
        try {
          callbacks.current.onMensaje?.(JSON.parse(e.data));
        } catch {
          // mensaje raro: lo ignoro
        }
      };

      s.onclose = (e) => {
        if (socket === s) socket = null;
        alCerrar(e.code, abrio);
      };
    }

    conectar();

    // Al volver a la pestaña (o prender la pantalla del celu) o al volver internet, reconecto al toque
    function reconectarYa() {
      if (terminado || socket) return;
      clearTimeout(reintento);
      espera = 1000;
      conectar();
    }
    function alVolver() {
      if (document.visibilityState === "visible") reconectarYa();
    }
    // El navegador avisa que se quedó sin internet: no espero al ping
    function sinInternet() {
      socket?.darPorCaido?.();
    }
    document.addEventListener("visibilitychange", alVolver);
    window.addEventListener("online", reconectarYa);
    window.addEventListener("offline", sinInternet);

    return () => {
      terminado = true;
      parar();
      clearTimeout(reintento);
      document.removeEventListener("visibilitychange", alVolver);
      window.removeEventListener("online", reconectarYa);
      window.removeEventListener("offline", sinInternet);
      if (socket) {
        socket.onclose = null;
        socket.close();
      }
    };
  }, [url]);

  return conectado;
}
