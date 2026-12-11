const configuredBase = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";
export const API_BASE = configuredBase.replace(/\/$/, "");

export class AdminApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = "AdminApiError";
    this.status = status;
  }
}

export function readCsrfCookie() {
  if (typeof document === "undefined") return "";
  const entry = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("smartfood_admin_csrf="));
  return entry ? decodeURIComponent(entry.slice("smartfood_admin_csrf=".length)) : "";
}

export async function adminApi(path, { token, method = "GET", body, headers: extraHeaders, signal, blob, onUploadProgress } = {}) {
  const headers = new Headers(extraHeaders || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let requestBody = body;
  if (body !== undefined && !(body instanceof FormData) && !(body instanceof Blob) && typeof body !== "string") {
    headers.set("Content-Type", "application/json");
    requestBody = JSON.stringify(body);
  }
  if (body instanceof Blob && onUploadProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open(method, `${API_BASE}${path}`);
      xhr.withCredentials = true;
      xhr.timeout = 240000;
      headers.forEach((value, key) => xhr.setRequestHeader(key, value));
      xhr.upload.onprogress = event => onUploadProgress(event.lengthComputable ? Math.round(event.loaded * 100 / event.total) : null);
      xhr.onerror = () => reject(new AdminApiError("APK upload connection failed."));
      xhr.ontimeout = () => reject(new AdminApiError("APK upload timed out."));
      xhr.onabort = () => reject(new AdminApiError("APK upload cancelled."));
      xhr.onload = () => {
        let data;
        try { data = JSON.parse(xhr.responseText); } catch { data = null; }
        if (xhr.status >= 200 && xhr.status < 300) resolve(data);
        else reject(new AdminApiError(typeof data?.detail === "string" ? data.detail : `Upload failed (${xhr.status}).`, xhr.status));
      };
      xhr.send(body);
    });
  }
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: requestBody,
    signal,
    credentials: "include",
    cache: "no-store",
  });
  if (response.ok && blob) return response.blob();
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    const message = Array.isArray(detail)
      ? detail.map((item) => item.msg).filter(Boolean).join(" ")
      : typeof detail === "string" ? detail : `Request failed (${response.status}).`;
    throw new AdminApiError(message || `Request failed (${response.status}).`, response.status);
  }
  return data;
}
