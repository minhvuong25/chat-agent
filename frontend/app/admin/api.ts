// Admin token lives in localStorage under its own key (separate from the customer token).
const API = process.env.NEXT_PUBLIC_API_BASE_URL;
const KEY = "adminToken";

export const getAdminToken = (): string | null => {
  try { return localStorage.getItem(KEY); } catch { return null; }
};
export const setAdminToken = (t: string) => localStorage.setItem(KEY, t);
export const clearAdminToken = () => localStorage.removeItem(KEY);

export async function adminLogin(shop: string, password: string): Promise<void> {
  const res = await fetch(`${API}/admin/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ shop: shop.trim().toLowerCase() || "default", password }),
  });
  if (!res.ok) throw new Error(res.status === 401 ? "Sai mã shop hoặc mật khẩu" : res.status === 429 ? "Thử quá nhiều lần. Vui lòng đợi một phút." : "Không đăng nhập được");
  setAdminToken((await res.json()).token);
}

/** GET an admin endpoint; a 401/403 means the session is gone, so go back to the login page. */
export async function adminGet<T>(path: string): Promise<T> {
  const res = await fetch(`${API}${path}`, { headers: { Authorization: `Bearer ${getAdminToken() ?? ""}` } });
  if (res.status === 401 || res.status === 403) {
    clearAdminToken();
    window.location.href = "/admin";
    throw new Error("unauthorized");
  }
  if (!res.ok) throw new Error(`Lỗi ${res.status}`);
  return res.json();
}

export async function adminPost<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${getAdminToken() ?? ""}` },
    body: JSON.stringify(body),
  });
  if (res.status === 401 || res.status === 403) {
    clearAdminToken();
    window.location.href = "/admin";
    throw new Error("unauthorized");
  }
  if (!res.ok) {
    let detail = "";
    try { detail = (await res.json()).detail; } catch { /* ignore */ }
    throw new Error(detail || `Lỗi ${res.status}`);
  }
  return res.json();
}

/** Upload one file (multipart) to an admin endpoint. */
export async function adminUpload<T>(path: string, file: File): Promise<T> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch(`${API}${path}`, { method: "POST", headers: { Authorization: `Bearer ${getAdminToken() ?? ""}` }, body: fd });
  if (res.status === 401 || res.status === 403) { clearAdminToken(); window.location.href = "/admin"; throw new Error("unauthorized"); }
  if (!res.ok) {
    let detail = "";
    try { detail = (await res.json()).detail; } catch { /* ignore */ }
    throw new Error(detail || `Lỗi ${res.status}`);
  }
  return res.json();
}

export async function adminDelete(path: string): Promise<void> {
  const res = await fetch(`${API}${path}`, { method: "DELETE", headers: { Authorization: `Bearer ${getAdminToken() ?? ""}` } });
  if (res.status === 401 || res.status === 403) { clearAdminToken(); window.location.href = "/admin"; throw new Error("unauthorized"); }
  if (!res.ok) throw new Error(`Lỗi ${res.status}`);
}

export async function adminPut<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${getAdminToken() ?? ""}` },
    body: JSON.stringify(body),
  });
  if (res.status === 401 || res.status === 403) { clearAdminToken(); window.location.href = "/admin"; throw new Error("unauthorized"); }
  if (!res.ok) {
    let detail = "";
    try { detail = (await res.json()).detail; } catch { /* ignore */ }
    throw new Error(detail || `Lỗi ${res.status}`);
  }
  return res.json();
}
