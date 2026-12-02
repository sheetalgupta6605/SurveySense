import React, { useState, useEffect, useCallback } from 'react';
import { getPendingResponses, markResponseSynced, clearSyncedResponses } from '../utils/offlineStorage';
import apiClient from '../api/client';

/**
 * OfflineSyncBanner
 * - Shows when there are pending offline responses
 * - Auto-syncs when the browser comes back online
 * - Displays success / failure counts after each sync attempt
 */
export default function OfflineSyncBanner() {
  const [isOnline, setIsOnline] = useState(navigator.onLine);
  const [pending, setPending] = useState(0);
  const [syncing, setSyncing] = useState(false);
  const [lastResult, setLastResult] = useState(null); // { ok, fail }

  // ── Track online status ───────────────────────────────────────────────────
  useEffect(() => {
    const goOnline = () => setIsOnline(true);
    const goOffline = () => setIsOnline(false);
    window.addEventListener('online', goOnline);
    window.addEventListener('offline', goOffline);
    return () => {
      window.removeEventListener('online', goOnline);
      window.removeEventListener('offline', goOffline);
    };
  }, []);

  // ── Refresh pending count ─────────────────────────────────────────────────
  const refreshPending = useCallback(async () => {
    try {
      const rows = await getPendingResponses();
      setPending(rows.length);
    } catch {
      // IndexedDB might not be available in some contexts
    }
  }, []);

  useEffect(() => {
    refreshPending();
    const interval = setInterval(refreshPending, 15_000);
    return () => clearInterval(interval);
  }, [refreshPending]);

  // ── Auto-sync when coming back online ────────────────────────────────────
  useEffect(() => {
    if (isOnline && pending > 0) {
      syncNow();
    }
  }, [isOnline]); // eslint-disable-line react-hooks/exhaustive-deps

  // ── Sync logic ────────────────────────────────────────────────────────────
  const syncNow = useCallback(async () => {
    if (syncing) return;
    setSyncing(true);
    setLastResult(null);

    let ok = 0;
    let fail = 0;

    try {
      const rows = await getPendingResponses();
      for (const row of rows) {
        try {
          // eslint-disable-next-line no-unused-vars
          const { localId, synced, savedAt, syncedAt, surveyId, ...payload } = row;
          await apiClient.post(`/surveyor/responses/${surveyId}`, payload);
          await markResponseSynced(localId);
          ok++;
        } catch (err) {
          // 409 Conflict = already received server-side (duplicate sync_id)
          if (err?.response?.status === 409) {
            await markResponseSynced(row.localId);
            ok++;
          } else {
            fail++;
          }
        }
      }
      await clearSyncedResponses();
    } catch {
      // unexpected error reading IndexedDB
      fail++;
    }

    setLastResult({ ok, fail });
    setSyncing(false);
    await refreshPending();
  }, [syncing, refreshPending]);

  // ── Nothing to show ───────────────────────────────────────────────────────
  if (pending === 0 && !lastResult) return null;

  // ── Banner UI ─────────────────────────────────────────────────────────────
  const bannerBase =
    'fixed bottom-4 left-1/2 -translate-x-1/2 z-50 flex items-center gap-3 px-5 py-3 rounded-xl shadow-lg text-sm font-medium transition-all';

  if (!isOnline) {
    return (
      <div
        className={bannerBase}
        style={{
          background: "var(--warning-bg)",
          color: "var(--emerald-900)",
          border: "1px solid var(--warning-border)",
        }}
      >
        <span>📶</span>
        <span>
          You are <strong>offline</strong>.{' '}
          {pending > 0 && `${pending} response${pending > 1 ? 's' : ''} queued for sync.`}
        </span>
      </div>
    );
  }

  if (syncing) {
    return (
      <div
        className={bannerBase}
        style={{
          background: "var(--soft-mint)",
          color: "var(--emerald-900)",
          border: "1px solid var(--emerald-200)",
        }}
      >
        <svg className="animate-spin h-4 w-4" style={{ color: "var(--emerald-900)" }} fill="none" viewBox="0 0 24 24">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
        </svg>
        <span>Syncing {pending} offline response{pending > 1 ? 's' : ''}…</span>
      </div>
    );
  }

  if (pending > 0) {
    return (
      <div
        className={bannerBase}
        style={{
          background: "var(--info-bg)",
          color: "var(--emerald-900)",
          border: "1px solid var(--border)",
        }}
      >
        <span>🔄</span>
        <span>
          {pending} response{pending > 1 ? 's' : ''} pending sync.
        </span>
        <button
          onClick={syncNow}
          className="ml-2 underline hover:no-underline font-semibold"
        >
          Sync now
        </button>
      </div>
    );
  }

  if (lastResult) {
    const allOk = lastResult.fail === 0;
    return (
      <div
        className={bannerBase}
        style={{
          background: allOk ? "var(--soft-mint)" : "var(--danger-bg)",
          color: "var(--emerald-900)",
          border: `1px solid ${allOk ? "var(--emerald-200)" : "var(--danger-border)"}`,
        }}
      >
        <span>{allOk ? '✅' : '⚠️'}</span>
        <span>
          Sync complete — {lastResult.ok} uploaded
          {lastResult.fail > 0 && `, ${lastResult.fail} failed`}.
        </span>
        <button
          onClick={() => setLastResult(null)}
          className="ml-2 text-lg leading-none opacity-60 hover:opacity-100"
          aria-label="Dismiss"
        >
          ×
        </button>
      </div>
    );
  }

  return null;
}
