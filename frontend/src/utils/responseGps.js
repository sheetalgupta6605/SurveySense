const MAX_FIX_AGE_MS = 30000;

export function currentGpsFix(fix, now = Date.now()) {
  if (!fix || !Number.isFinite(fix.lat) || Math.abs(fix.lat) > 90 ||
      !Number.isFinite(fix.lng) || Math.abs(fix.lng) > 180 ||
      !Number.isFinite(fix.acc) || fix.acc < 0) return null;
  const age = now - Date.parse(fix.capturedAt);
  return Number.isFinite(age) && age >= 0 && age <= MAX_FIX_AGE_MS ? fix : null;
}

// Recheck the live session fix after each request: the watch may update while waiting.
export async function getResponseGps(getLatestFix, geolocation = navigator.geolocation) {
  if (!geolocation) return { error: "Location is unavailable. Use a browser that supports location services." };
  try {
    if (globalThis.navigator?.permissions?.query) {
      const permission = await globalThis.navigator.permissions.query({ name: "geolocation" });
      if (permission.state === "denied") return { error: "Location permission is blocked. Allow location access for this site in your browser and try again." };
    }
  } catch { /* Some browsers do not support querying geolocation permission. */ }
  const recent = () => currentGpsFix(getLatestFix?.());
  const existing = recent();
  if (existing) return { coords: existing };
  const request = (options) => new Promise((resolve) => {
    try {
      geolocation.getCurrentPosition(
        (pos) => resolve({ coords: currentGpsFix({ lat: pos.coords.latitude, lng: pos.coords.longitude, acc: pos.coords.accuracy, capturedAt: new Date(pos.timestamp).toISOString() }) }),
        (error) => resolve({ code: error.code }), options
      );
    } catch { resolve({ code: 2 }); }
  });
  const first = await request({ enableHighAccuracy: true, timeout: 10000, maximumAge: 0 });
  if (first.coords) return first;
  if (first.code === 1) return { error: "Location permission is blocked. Allow location access for this site in your browser and try again." };
  const duringFirst = recent();
  if (duringFirst) return { coords: duringFirst };
  const fallback = await request({ enableHighAccuracy: false, timeout: 15000, maximumAge: MAX_FIX_AGE_MS });
  if (fallback.coords) return fallback;
  if (fallback.code === 1) return { error: "Location permission is blocked. Allow location access for this site in your browser and try again." };
  const duringFallback = recent();
  if (duringFallback) return { coords: duringFallback };
  return { error: "Your device could not get a current location. Check device location services and your signal, then try again." };
}
