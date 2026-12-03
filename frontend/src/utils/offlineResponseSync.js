import api from "../api/client";
import { getPendingResponses, removeSyncedResponse } from "./offlineStorage";

const running = new Map();

export function syncOfflineResponses(ownerId) {
  if (!ownerId) return Promise.resolve({ uploaded: 0, failed: 0 });
  const key = String(ownerId);
  if (running.has(key)) return running.get(key);
  const token = localStorage.getItem("smart_survey_token");
  const sync = async () => {
    let uploaded = 0, failed = 0;
    for (const row of await getPendingResponses(ownerId)) {
      if (!token || localStorage.getItem("smart_survey_token") !== token) break;
      const { localId, ownerId: storedOwner, surveyId, synced, savedAt, syncedAt, ...payload } = row;
      try {
        await api.post(`/surveyor/responses/${surveyId}`, payload, { headers: { Authorization: `Bearer ${token}` } });
        await removeSyncedResponse(localId);
        uploaded += 1;
      } catch {
        // Retain all failures, including conflicts, for review or retry.
        failed += 1;
        break;
      }
    }
    if (uploaded) window.dispatchEvent(new Event("surveysense:responses-synced"));
    return { uploaded, failed };
  };
  const task = (navigator.locks?.request
    ? navigator.locks.request(`surveysense-response-sync-${key}`, { ifAvailable: true }, (lock) => lock ? sync() : { uploaded: 0, failed: 0 })
    : sync()).finally(() => running.delete(key));
  running.set(key, task);
  return task;
}