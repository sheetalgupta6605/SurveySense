export default function StatusBadge({ value }) {
  const normalized = String(value || "").toLowerCase();
  let cls = "badge-neutral";
  if (["approved", "published", "active", "verified", "completed"].includes(normalized)) {
    cls = "badge-success";
  } else if (["pending_approval", "draft", "pending"].includes(normalized)) {
    cls = "badge-warning";
  } else if (["rejected", "suspended", "inactive", "deactivated"].includes(normalized)) {
    cls = "badge-danger";
  } else if (["admin", "surveyor"].includes(normalized)) {
    cls = "badge-info";
  }

  const label = normalized.replace(/_/g, " ");
  return <span className={`badge ${cls}`}>{label}</span>;
}
