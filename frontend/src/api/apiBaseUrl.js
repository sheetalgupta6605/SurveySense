// The Render static site does not proxy API requests to the backend.
export function resolveApiBaseUrl(configuredUrl, backendOrigin, hostname) {
  const base = configuredUrl?.trim();
  if (hostname === "surveysense-frontend.onrender.com" && (!base || base.startsWith("/"))) {
    const origin = backendOrigin?.trim() || "https://surveysense-uhaw.onrender.com";
    return `${origin.replace(/\/$/, "")}${base || "/api/v1"}`;
  }
  return base || "/api/v1";
}
