// Axios returns the backend payload in response.data.
export function readAuthUser(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  if (typeof value.role !== "string" || !["admin", "surveyor"].includes(value.role)) return null;
  return value;
}

export function readLoginResponse(response) {
  const body = response?.data;
  if (!body || typeof body !== "object" || typeof body.access_token !== "string" || !body.access_token.trim()) {
    throw new Error("Login returned an invalid session. Please try again.");
  }
  return { token: body.access_token, user: readAuthUser(body.user) };
}
