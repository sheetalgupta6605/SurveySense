/**
 * offlineStorage.js
 * IndexedDB helpers for storing survey responses when offline.
 * DB: smart_survey_offline  |  Store: pending_responses
 */

const DB_NAME = 'smart_survey_offline';
const DB_VERSION = 1;
const STORE_NAME = 'pending_responses';

/** Open (or create) the IndexedDB database */
function openDB() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);

    req.onupgradeneeded = (event) => {
      const db = event.target.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        const store = db.createObjectStore(STORE_NAME, {
          keyPath: 'localId',
          autoIncrement: true,
        });
        store.createIndex('sync_id', 'sync_id', { unique: true });
        store.createIndex('synced', 'synced', { unique: false });
      }
    };

    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

/**
 * Save a response payload to IndexedDB for later sync.
 * @param {Object} payload – the full response body that would be POSTed to the backend
 * @returns {Promise<number>} the auto-generated localId
 */
export async function saveOfflineResponse(payload) {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite');
    const store = tx.objectStore(STORE_NAME);
    const record = { ...payload, synced: 0, savedAt: new Date().toISOString() };
    const req = store.add(record);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

/**
 * Retrieve all pending (un-synced) responses.
 * @returns {Promise<Array>}
 */
export async function getPendingResponses() {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readonly');
    const store = tx.objectStore(STORE_NAME);
    const index = store.index('synced');
    const req = index.getAll(0); // synced === 0
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

/**
 * Mark a locally-stored response as synced so it won't be re-uploaded.
 * @param {number} localId – the auto-increment key returned by saveOfflineResponse
 */
export async function markResponseSynced(localId) {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite');
    const store = tx.objectStore(STORE_NAME);
    const getReq = store.get(localId);
    getReq.onsuccess = () => {
      const record = getReq.result;
      if (!record) return resolve(); // already gone
      record.synced = 1;
      record.syncedAt = new Date().toISOString();
      const putReq = store.put(record);
      putReq.onsuccess = () => resolve();
      putReq.onerror = () => reject(putReq.error);
    };
    getReq.onerror = () => reject(getReq.error);
  });
}

/**
 * Delete all records that have already been synced (housekeeping).
 * @returns {Promise<number>} count of records deleted
 */
export async function clearSyncedResponses() {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite');
    const store = tx.objectStore(STORE_NAME);
    const index = store.index('synced');
    const req = index.getAll(1); // synced === 1
    req.onsuccess = () => {
      const records = req.result;
      let deleted = 0;
      records.forEach((r) => {
        store.delete(r.localId);
        deleted++;
      });
      tx.oncomplete = () => resolve(deleted);
      tx.onerror = () => reject(tx.error);
    };
    req.onerror = () => reject(req.error);
  });
}

/**
 * Count pending (un-synced) responses.
 * @returns {Promise<number>}
 */
export async function countPendingResponses() {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readonly');
    const store = tx.objectStore(STORE_NAME);
    const index = store.index('synced');
    const req = index.count(0);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
