// Same-origin API client for the FastAPI backend.
// Every mutating request carries the CSRF header required by the server.

export class ApiError extends Error {
  constructor(message, { status = 0, code = "ERROR", payload = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.payload = payload;
  }
}

const CSRF_HEADERS = { "X-Requested-With": "HumanText" };

function parseFilename(disposition) {
  if (!disposition) return null;
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (utf8) {
    try {
      return decodeURIComponent(utf8[1]);
    } catch {
      return utf8[1];
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(disposition);
  return plain ? plain[1] : null;
}

async function parseError(response) {
  let payload = null;
  let message = `Request failed (${response.status}).`;
  try {
    const text = await response.text();
    if (text) {
      try {
        payload = JSON.parse(text);
        message = payload.detail || payload.message || message;
      } catch {
        message = text.slice(0, 300);
      }
    }
  } catch {
    /* response body unreadable */
  }
  if (response.status === 401) {
    window.dispatchEvent(new CustomEvent("ht:unauthorized"));
  }
  return new ApiError(message, {
    status: response.status,
    code: payload?.code || "ERROR",
    payload,
  });
}

async function request(path, { method = "GET", json, form, signal, raw = false } = {}) {
  const headers = {};
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  }
  if (form !== undefined) {
    body = form;
  }
  if (method !== "GET" && method !== "HEAD") {
    Object.assign(headers, CSRF_HEADERS);
  }
  let response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body,
      signal,
      credentials: "same-origin",
      cache: "no-store",
    });
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiError(
      "Could not reach the HumanText server. Check that it is running and try again.",
      { code: "NETWORK" },
    );
  }
  if (!response.ok) throw await parseError(response);
  if (raw) {
    return {
      blob: await response.blob(),
      filename: parseFilename(response.headers.get("Content-Disposition")),
    };
  }
  if (response.status === 204) return {};
  const type = response.headers.get("Content-Type") || "";
  if (type.includes("application/json")) return response.json();
  return response.text();
}

export const api = {
  get: (path, options) => request(path, { ...options, method: "GET" }),
  post: (path, json, options) => request(path, { ...options, method: "POST", json }),
  patch: (path, json, options) => request(path, { ...options, method: "PATCH", json }),
  del: (path, json, options) => request(path, { ...options, method: "DELETE", json }),
  blob: (path, options = {}) => request(path, { ...options, raw: true }),
  async upload(path, file, fields = {}) {
    const form = new FormData();
    form.append("file", file);
    for (const [key, value] of Object.entries(fields)) {
      form.append(key, String(value));
    }
    return request(path, { method: "POST", form });
  },
};

export function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename || "humantext-download";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

export async function downloadPost(path, payload, fallbackName) {
  const { blob, filename } = await api.blob(path, { method: "POST", json: payload });
  saveBlob(blob, filename || fallbackName);
  return filename || fallbackName;
}

export async function downloadGet(path, fallbackName) {
  const { blob, filename } = await api.blob(path, { method: "GET" });
  saveBlob(blob, filename || fallbackName);
  return filename || fallbackName;
}

export function errorMessage(error) {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}
