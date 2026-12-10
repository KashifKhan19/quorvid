// Same-origin calls to the backend's private admin port. The sign-in token lives only in this tab's sessionStorage
// (gone when the tab closes) and is never put in a URL.

const KEY = "qv_admin_token";
let onAuthLost = () => {};

export const setAuthLostHandler = (fn) => { onAuthLost = fn; };
export const getToken = () => { try { return sessionStorage.getItem(KEY) || ""; } catch { return ""; } };
export const setToken = (t) => { try { sessionStorage.setItem(KEY, t); } catch { /* ignore */ } };
export const clearToken = () => { try { sessionStorage.removeItem(KEY); } catch { /* ignore */ } };
export const isLoggedIn = () => !!getToken();

async function request(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}`, ...options.headers },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { const b = await res.json(); detail = typeof b.detail === "string" ? b.detail : JSON.stringify(b.detail || b); } catch { /* ignore */ }
    if (res.status === 401 && !path.endsWith("/login")) { clearToken(); onAuthLost(); }
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return res.status === 204 ? null : res.json();
}

const json = (method, body) => ({ method, body: JSON.stringify(body) });
const qs = (o) => {
  const p = new URLSearchParams();
  Object.entries(o).forEach(([k, v]) => { if (v !== "" && v != null) p.set(k, v); });
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  login: (password, code) => request("/api/admin/login", json("POST", { password, code })),
  logout: () => request("/api/admin/logout", { method: "POST" }),
  session: () => request("/api/admin/session"),
  overview: (days) => request(`/api/admin/overview?days=${days}`),
  getFinance: () => request("/api/admin/finance/settings"),
  setFinance: (fixed_monthly_cost_cents) => request("/api/admin/finance/settings", json("PUT", { fixed_monthly_cost_cents })),

  users: (q, sort) => request(`/api/admin/users${qs({ q, sort, limit: 300 })}`),
  user: (id) => request(`/api/admin/users/${id}`),
  suspend: (id, suspended, reason) => request(`/api/admin/users/${id}/suspend`, json("POST", { suspended, reason: reason || "" })),
  credits: (id, delta, reason) => request(`/api/admin/users/${id}/credits`, json("POST", { delta, reason })),
  erase: (id, confirm_email) => request(`/api/admin/users/${id}/erase`, json("POST", { confirm_email })),

  purchases: () => request("/api/admin/purchases?limit=300"),
  refund: (id) => request(`/api/admin/purchases/${id}/refund`, { method: "POST" }),

  jobs: (q, status, user_id) => request(`/api/admin/jobs${qs({ q, status, user_id, limit: 120 })}`),
  deleteJob: (id, reason) => request(`/api/admin/jobs/${id}${qs({ reason })}`, { method: "DELETE" }),
  audit: () => request("/api/admin/audit?limit=500"),

  // pricing screens
  getSiteConfig: () => request("/api/admin/pricing/config"),
  updateSiteConfig: (fields) => request("/api/admin/pricing/config", json("PATCH", fields)),
  listCosts: () => request("/api/admin/pricing/costs"),
  updateCost: (key, cost) => request(`/api/admin/pricing/costs/${key}`, json("PATCH", { cost })),
  listPackages: () => request("/api/admin/pricing/packages"),
  createPackage: (p) => request("/api/admin/pricing/packages", json("POST", p)),
  updatePackage: (id, f) => request(`/api/admin/pricing/packages/${id}`, json("PATCH", f)),
};
