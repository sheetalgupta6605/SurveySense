import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { getPendingResponses } from "../utils/offlineStorage";
import { syncOfflineResponses } from "../utils/offlineResponseSync";

export default function OfflineSyncBanner() {
  const { user } = useAuth();
  const ownerId = user?.role === "surveyor" ? user.id : null;
  const [pending, setPending] = useState(0);
  const [online, setOnline] = useState(navigator.onLine);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState("");
  const running = useRef(false);
  const refresh = useCallback(async () => {
    if (!ownerId) return;
    try { setPending((await getPendingResponses(ownerId)).length); }
    catch { setError("Offline response storage is unavailable."); }
  }, [ownerId]);
  const sync = useCallback(async () => {
    if (!ownerId || running.current || !navigator.onLine) return;
    running.current = true;
    setSyncing(true);
    try {
      const result = await syncOfflineResponses(ownerId);
      setError(result.failed ? "Some responses could not sync. They remain saved on this device." : "");
    } catch { setError("Could not sync responses. They remain saved on this device."); }
    finally { running.current = false; setSyncing(false); await refresh(); }
  }, [ownerId, refresh]);
  useEffect(() => {
    if (!ownerId) return undefined;
    const changed = () => { refresh(); if (navigator.onLine) sync(); };
    const goOnline = () => { setOnline(true); changed(); };
    const goOffline = () => setOnline(false);
    window.addEventListener("online", goOnline);
    window.addEventListener("offline", goOffline);
    window.addEventListener("surveysense:offline-response-saved", changed);
    window.addEventListener("surveysense:responses-synced", refresh);
    changed();
    const timer = setInterval(changed, 30000);
    return () => { clearInterval(timer); window.removeEventListener("online", goOnline); window.removeEventListener("offline", goOffline); window.removeEventListener("surveysense:offline-response-saved", changed); window.removeEventListener("surveysense:responses-synced", refresh); };
  }, [ownerId, refresh, sync]);
  if (!ownerId || (!pending && !syncing && !error)) return null;
  return <div className="offline-response-banner" role="status">
    <span>{syncing ? "Syncing saved responses…" : `${pending} response${pending === 1 ? "" : "s"} saved on this device${online ? " and waiting to sync" : " while offline"}.`}</span>
    {error && <span>{error}</span>}
    {online && pending > 0 && <button type="button" className="btn btn-secondary btn-sm" onClick={sync} disabled={syncing}>Sync now</button>}
  </div>;
}