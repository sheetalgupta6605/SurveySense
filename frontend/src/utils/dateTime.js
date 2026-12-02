// MySQL returns UTC DATETIME values without an offset.
export function utcDate(value) {
  if (value instanceof Date) return value;
  if (typeof value !== "string") return new Date(value);
  const normalized = value.replace(" ", "T");
  return new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(normalized) ? normalized : `${normalized}Z`);
}
export function formatDateTime(value, options = {}) { return utcDate(value).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", ...options }); }
export function formatDate(value, options = {}) { return utcDate(value).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", ...options }); }
export function formatTime(value, options = {}) { return utcDate(value).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", ...options }); }
export function istDateKey(value) { return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(utcDate(value)); }
export function istInputToUtc(value) { return new Date(`${value}:00+05:30`).toISOString(); }
