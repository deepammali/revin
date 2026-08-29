const API_BASE = "/api";

async function fetchJSON(url, options = {}) {
  const res = await fetch(`${API_BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
}

export function getStats() {
  return fetchJSON("/stats");
}

export function getProfiles(params = {}) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v) qs.set(k, v);
  }
  const q = qs.toString();
  return fetchJSON(`/profiles${q ? `?${q}` : ""}`);
}

export function getProfile(id) {
  return fetchJSON(`/profiles/${id}`);
}

export function deleteProfile(id) {
  return fetchJSON(`/profiles/${id}`, { method: "DELETE" });
}

export function startScrape(url, useCredentials = false, cookieFile = "cookies.json") {
  return fetchJSON("/scrape", {
    method: "POST",
    body: JSON.stringify({ url, use_credentials: useCredentials, cookie_file: cookieFile }),
  });
}

export function getScrapeStatus(jobId) {
  return fetchJSON(`/scrape/${jobId}`);
}

export function getHistory(params = {}) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v) qs.set(k, v);
  }
  const q = qs.toString();
  return fetchJSON(`/history${q ? `?${q}` : ""}`);
}
