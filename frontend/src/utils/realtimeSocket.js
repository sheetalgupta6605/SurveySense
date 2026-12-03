import api, { BACKEND_ORIGIN } from "../api/client";

function socketUrl(path) {
  const apiBase = api.defaults.baseURL || "/api/v1";
  const socketBase = /^https?:\/\//i.test(apiBase) ? apiBase : (BACKEND_ORIGIN || apiBase);
  const base = new URL(socketBase, window.location.origin);
  base.protocol = base.protocol === "https:" ? "wss:" : "ws:";
  base.pathname = `/api/v1${path}`;
  base.search = "";
  base.hash = "";
  return base.toString();
}

// Delay creation until after the current effect settles, preventing duplicate
// connecting sockets during React StrictMode's setup/cleanup cycle.
export function openRealtimeSocket({ path, onOpen, onMessage, onStatus, gps = false }) {
  let stopped = false, socket = null, connectTimer = null, retryTimer = null, pingTimer = null;
  let attempts = 0, authenticated = false;
  const status = (value) => { if (!stopped) onStatus?.(value); };
  const schedule = () => {
    if (stopped || retryTimer) return;
    if (!localStorage.getItem("smart_survey_token")) { status("disconnected"); return; }
    const delay = Math.min(30000, 1000 * 2 ** Math.min(attempts++, 5));
    status("reconnecting");
    retryTimer = setTimeout(() => { retryTimer = null; connect(); }, delay);
  };
  const connect = () => {
    if (stopped || socket) return;
    if (!navigator.onLine) { status("reconnecting"); return; }
    const token = localStorage.getItem("smart_survey_token");
    if (!token) { status("disconnected"); return; }
    status("connecting");
    let current;
    try { current = new WebSocket(socketUrl(path)); }
    catch { schedule(); return; }
    socket = current;
    authenticated = false;
    current.onopen = () => {
      if (stopped || localStorage.getItem("smart_survey_token") !== token) { current.close(); return; }
      current.send(JSON.stringify({ type: "authenticate", token }));
    };
    current.onmessage = (event) => {
      if (stopped || socket !== current) return;
      if (!authenticated) {
        try {
          if (JSON.parse(event.data).type !== "authenticated") return;
          authenticated = true;
          attempts = 0;
          status("connected");
          onOpen?.();
          pingTimer = setInterval(() => {
            if (current.readyState === WebSocket.OPEN) current.send(gps ? JSON.stringify({ type: "ping" }) : "ping");
          }, 25000);
        } catch { /* Ignore non-authentication frames. */ }
        return;
      }
      if (event.data === "pong") return;
      if (gps) { try { if (JSON.parse(event.data).type === "pong") return; } catch { /* Pass other messages through. */ } }
      onMessage?.(event);
    };
    // Browser WebSockets emit close after error; let that event own retries.
    current.onerror = () => {};
    current.onclose = (event) => {
      clearInterval(pingTimer);
      if (socket === current) socket = null;
      authenticated = false;
      if (stopped) return;
      if (event.code === 4001 || event.code === 4003) { status("disconnected"); return; }
      schedule();
    };
  };
  const online = () => { if (retryTimer) { clearTimeout(retryTimer); retryTimer = null; } connect(); };
  window.addEventListener("online", online);
  connectTimer = setTimeout(connect, 0);
  return () => {
    stopped = true;
    clearTimeout(connectTimer);
    clearTimeout(retryTimer);
    clearInterval(pingTimer);
    window.removeEventListener("online", online);
    if (socket?.readyState === WebSocket.OPEN) socket.close();
    // If still CONNECTING, onopen closes it after the handshake instead of
    // calling close early and producing a browser warning.
  };
}