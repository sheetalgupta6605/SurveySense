/** Offline response queue and question cache, scoped to the signed-in surveyor. */
const DB_NAME = "smart_survey_offline";
const DB_VERSION = 2;
const RESPONSES = "pending_responses";
const SURVEYS = "survey_question_cache";

function openDB() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(RESPONSES)) {
        const store = db.createObjectStore(RESPONSES, { keyPath: "localId", autoIncrement: true });
        store.createIndex("sync_id", "sync_id", { unique: true });
        store.createIndex("synced", "synced", { unique: false });
      }
      if (!db.objectStoreNames.contains(SURVEYS)) db.createObjectStore(SURVEYS, { keyPath: ["ownerId", "surveyId"] });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
    request.onblocked = () => reject(new Error("Offline storage is blocked by another tab."));
  });
}

async function transact(storeName, mode, action) {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, mode);
    const request = action(tx.objectStore(storeName));
    tx.oncomplete = () => { db.close(); resolve(request.result); };
    tx.onerror = () => { db.close(); reject(tx.error || request.error); };
    tx.onabort = () => { db.close(); reject(tx.error || new Error("Offline storage failed.")); };
  });
}

export function saveOfflineResponse({ ownerId, surveyId, ...payload }) {
  if (!ownerId || !surveyId || !payload.sync_id) return Promise.reject(new Error("Missing response ownership or identifier."));
  return transact(RESPONSES, "readwrite", (store) => store.add({ ...payload, ownerId, surveyId, synced: 0, savedAt: new Date().toISOString() }));
}

export async function getPendingResponses(ownerId) {
  if (!ownerId) return [];
  const rows = await transact(RESPONSES, "readonly", (store) => store.index("synced").getAll(0));
  // Older unowned records remain untouched rather than being sent as another user.
  return rows.filter((row) => String(row.ownerId) === String(ownerId)).sort((a, b) => a.localId - b.localId);
}

export function removeSyncedResponse(localId) {
  return transact(RESPONSES, "readwrite", (store) => store.delete(localId));
}

export function cacheSurveyQuestions(ownerId, surveyId, survey) {
  if (!ownerId || !surveyId) return Promise.reject(new Error("Missing survey owner."));
  return transact(SURVEYS, "readwrite", (store) => store.put({ ownerId: String(ownerId), surveyId: String(surveyId), survey }));
}

export async function getCachedSurveyQuestions(ownerId, surveyId) {
  if (!ownerId || !surveyId) return null;
  const row = await transact(SURVEYS, "readonly", (store) => store.get([String(ownerId), String(surveyId)]));
  return row?.survey || null;
}