import { useEffect } from "react";

export function useAutoDismiss(value, clearFn, delayMs = 3500) {
  useEffect(() => {
    if (!value) return undefined;
    const timer = setTimeout(() => {
      clearFn("");
    }, delayMs);
    return () => clearTimeout(timer);
  }, [value, clearFn, delayMs]);
}
