import { useEffect, useState } from "react";
import api, { BACKEND_ORIGIN } from "../api/client";
import { useAuth } from "../context/AuthContext";

async function fetchFile(path) {
  if (!path?.startsWith("/uploads/")) throw new Error("Invalid file path");
  const response = await api.get(`${BACKEND_ORIGIN || window.location.origin}${path}`, { responseType: "blob" });
  return URL.createObjectURL(response.data);
}

export function SecureImage({ path, ...props }) {
  const { user } = useAuth();
  const [url, setUrl] = useState("");
  useEffect(() => {
    let active = true, objectUrl;
    setUrl("");
    if (path && user) fetchFile(path).then((value) => {
      if (active) { objectUrl = value; setUrl(value); } else URL.revokeObjectURL(value);
    }).catch(() => {});
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [path, user?.id]);
  return url ? <img src={url} {...props} /> : null;
}

export function SecureFileButton({ path, children, className }) {
  const [error, setError] = useState("");
  const open = async () => {
    const tab = window.open("", "_blank");
    if (!tab) { setError("Allow pop-ups to view this document."); return; }
    tab.opener = null;
    try {
      const url = await fetchFile(path);
      tab.location.replace(url);
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch { tab.close(); setError("Unable to open this document."); }
  };
  return <><button type="button" className={className} onClick={open}>{children}</button>{error && <span role="alert">{error}</span>}</>;
}
