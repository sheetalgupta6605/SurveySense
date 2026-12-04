// The Render static site does not proxy API requests to the backend.
export function resolveApiBaseUrl(configuredUrl, backendOrigin, hostname) {
  const base = configuredUrl?.trim();
  if (hostname === "surveysense-frontend.onrender.com" && (!base || base.startsWith("/"))) {
    const origin = backendOrigin?.trim() || "https://surveysense-uhaw.onrender.com";
    return `${origin.replace(/\/$/, "")}${base || "/api/v1"}`;
  }
  return base || "/api/v1";
}

// Share paths are returned as root-relative API paths by the backend.
export function resolvePublicApiUrl(path, apiBase, backendOrigin, pageOrigin) {
  const base = apiBase || "/api/v1";
  const source = /^https?:\/\//i.test(base) ? base : (backendOrigin || base);
  return new URL(path, new URL(source, pageOrigin).origin).href;
}
