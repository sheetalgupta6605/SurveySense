// GPS fixes are kept locally until the server acknowledges them.
const DB_NAME = "surveysense_gps_queue";
const STORE = "points";

function openQueue() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE, { keyPath: "id", autoIncrement: true });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function transaction(mode, action) {
  const db = await openQueue();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    const request = action(tx.objectStore(STORE));
    tx.oncomplete = () => { db.close(); resolve(request.result); };
    tx.onerror = () => { db.close(); reject(tx.error); };
    tx.onabort = () => { db.close(); reject(tx.error || new Error("GPS storage transaction failed")); };
  });
}

export const queueGpsPoint = (owner, sessionId, point) => transaction("readwrite", (store) => store.add({ owner, sessionId, point }));
export async function pendingGpsPoints(owner, sessionId) {
  const records = await transaction("readonly", (store) => store.getAll());
  return records.filter((record) => record.owner === owner && record.sessionId === sessionId)
    .sort((a, b) => a.point.recorded_at.localeCompare(b.point.recorded_at) || a.id - b.id);
}
export const removeGpsPoint = (id) => transaction("readwrite", (store) => store.delete(id));
