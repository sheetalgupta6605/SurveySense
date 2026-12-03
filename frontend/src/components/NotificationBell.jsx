import { formatDateTime, formatDate, formatTime } from "../utils/dateTime";
import { useEffect, useState } from "react";
import { Bell } from "lucide-react";
import api, { BACKEND_ORIGIN } from "../api/client";

function buildNotifWsUrl() {
  const token = localStorage.getItem("smart_survey_token") || "";
  if (BACKEND_ORIGIN) {
    const wsBase = BACKEND_ORIGIN.replace(/^http/, "ws");
    return `${wsBase}/api/v1/ws/notifications?token=${encodeURIComponent(token)}`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/api/v1/ws/notifications?token=${encodeURIComponent(token)}`;
}

export default function NotificationBell({ open, onToggle }) {
  const [items, setItems] = useState([]);
  const [unread, setUnread] = useState(0);

  const loadNotifications = async () => {
    try {
      const res = await api.get("/notifications", { params: { limit: 20 } });
      setItems(res.data?.items || []);
      setUnread(res.data?.unread_count || 0);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadNotifications();

    let ws;
    let pingTimer;
    let reconnectTimer;
    let stopped = false;
    const connect = () => {
    if (stopped) return;
    try {
      ws = new WebSocket(buildNotifWsUrl());
      ws.onopen = () => {
        loadNotifications();
        window.dispatchEvent(new Event("surveysense:counts-changed"));
        pingTimer = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) ws.send("ping");
        }, 30000);
      };
      ws.onmessage = (e) => {
        if (e.data === "pong") return;
        try {
          const msg = JSON.parse(e.data);
          if (msg.event === "notification") {
            loadNotifications();
            window.dispatchEvent(new Event("surveysense:counts-changed"));
          }
        } catch {
          // ignore
        }
      };
      ws.onclose = () => { clearInterval(pingTimer); if (!stopped) reconnectTimer = setTimeout(connect, 3000); };
      ws.onerror = () => ws.close();
    } catch {
      if (!stopped) reconnectTimer = setTimeout(connect, 3000);
    }
    };
    connect();

    const poll = setInterval(loadNotifications, 60000);
    return () => {
      stopped = true;
      clearInterval(poll);
      clearTimeout(reconnectTimer);
      if (pingTimer) clearInterval(pingTimer);
      if (ws) ws.close();
    };
  }, []);

  const markRead = async (id) => {
    try {
      await api.patch(`/notifications/${id}/read`);
      await loadNotifications();
    } catch {
      // ignore
    }
  };

  const markAllRead = async () => {
    try {
      await api.post("/notifications/read-all");
      setItems((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setUnread(0);
    } catch {
      // ignore
    }
  };

  return (
    <div className="notification-wrap">
      <button
        type="button"
        onClick={onToggle}
        className="topbar-icon-btn"
        style={{ position: "relative" }}
        aria-label="Notifications"
        aria-expanded={open}
        aria-controls="notification-menu"
      >
        <Bell size={18} />
        {unread > 0 && (
          <span
            style={{
              position: "absolute",
              top: "-5px",
              right: "-5px",
              background: "var(--primary)",
              color: "#FFFDF9",
              borderRadius: "999px",
              fontSize: "10px",
              fontWeight: 700,
              padding: "1px 5px",
              lineHeight: 1.3,
            }}
          >
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>

      {open && (
        <div
          id="notification-menu"
          className="notification-menu"
          style={{
            background: "var(--surface)",
            color: "var(--text-primary)",
            border: "1px solid var(--border)",
            borderRadius: "12px",
            boxShadow: "var(--shadow-md)",
            padding: "12px",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "10px" }}>
            <strong style={{ fontSize: "14px", color: "var(--emerald-900)" }}>Notifications</strong>
            {unread > 0 && (
              <button
                type="button"
                onClick={markAllRead}
                style={{ fontSize: "12px", color: "var(--emerald-700)", background: "none", border: "none", cursor: "pointer", fontWeight: 600 }}
              >
                Mark all read
              </button>
            )}
          </div>

          {items.length === 0 ? (
            <p style={{ fontSize: "13px", color: "var(--text-muted)", margin: 0 }}>No notifications yet.</p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
              {items.map((n) => (
                <div
                  key={n.id}
                  onClick={() => !n.is_read && markRead(n.id)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(event) => { if (!n.is_read && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); markRead(n.id); } }}
                  style={{
                    padding: "8px 10px",
                    borderRadius: "8px",
                    background: n.is_read ? "var(--bg-light)" : "var(--soft-mint)",
                    border: "1px solid var(--border)",
                    cursor: n.is_read ? "default" : "pointer",
                  }}
                >
                  <div style={{ fontWeight: n.is_read ? 500 : 700, fontSize: "13px" }}>{n.title}</div>
                  <div style={{ fontSize: "12px", color: "var(--text-secondary)", marginTop: "2px" }}>{n.message}</div>
                  <div style={{ fontSize: "10px", color: "var(--text-muted)", marginTop: "4px" }}>
                    {formatDateTime(n.created_at)}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
