const BASE_URL = "http://localhost:8420";

async function handle(res) {
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    const detail = body.detail || `Request failed with ${res.status}`;
    const err = new Error(detail);
    err.status = res.status;
    err.detail = body.detail || res.statusText || null;
    err.url = res.url;
    throw err;
  }
  return res.json();
}

export const api = {
  getCategories: () => fetch(`${BASE_URL}/api/categories`).then(handle),

  getStatus: () => fetch(`${BASE_URL}/api/status`).then(handle),

  getSchema: () => fetch(`${BASE_URL}/api/schema`).then(handle),

  getGlobe: () => fetch(`${BASE_URL}/api/globe`).then(handle),

  upload: (category, file) => {
    const form = new FormData();
    form.append("category", category);
    form.append("file", file);
    return fetch(`${BASE_URL}/api/upload`, { method: "POST", body: form }).then(
      handle,
    );
  },

  chat: (messages) =>
    fetch(`${BASE_URL}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages }),
    }).then(handle),

  getAudit: (limit = 100) =>
    fetch(`${BASE_URL}/api/audit?limit=${limit}`).then(handle),

  retentionPreview: (days) =>
    fetch(`${BASE_URL}/api/retention/preview`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ days }),
    }).then(handle),

  retentionExecute: (days) =>
    fetch(`${BASE_URL}/api/retention/execute`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ days }),
    }).then(handle),

  getBasin: (name, lat, lng, days) => {
    const params = new URLSearchParams();
    if (name != null) params.set("name", name);
    if (lat != null) params.set("lat", lat);
    if (lng != null) params.set("lng", lng);
    if (days != null) params.set("days", days);
    return fetch(`${BASE_URL}/api/basin?${params.toString()}`).then(handle);
  },

  getProviders: () => fetch(`${BASE_URL}/api/providers`).then(handle),

  getHealth: () => fetch(`${BASE_URL}/api/health`).then(handle),

  setProvider: (id, enabled) =>
    fetch(`${BASE_URL}/api/providers`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id, enabled }),
    }).then(handle),
};
