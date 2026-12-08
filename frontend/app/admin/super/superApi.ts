// Operator token lives under its own key, separate from a shop admin's and a customer's.
const API = process.env.NEXT_PUBLIC_API_BASE_URL;
const KEY = "superToken";

export const getSuperToken = (): string | null => { try { return localStorage.getItem(KEY); } catch { return null; } };
export const clearSuperToken = () => localStorage.removeItem(KEY);

export async function superLogin(password: string): Promise<void> {
  const res = await fetch(`${API}/super/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password }) });
  if (!res.ok) throw new Error(res.status === 404 ? "Chưa bật console: đặt SUPER_ADMIN_PASSWORD trong .env của backend" : res.status === 429 ? "Thử quá nhiều lần. Vui lòng đợi một phút." : "Sai mật khẩu");
  localStorage.setItem(KEY, (await res.json()).token);
}

export async function superCall<T>(method: "GET" | "POST" | "PUT", path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API}/super${path}`, {
    method,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${getSuperToken() ?? ""}` },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401 || res.status === 403) { clearSuperToken(); window.location.reload(); throw new Error("unauthorized"); }
  if (!res.ok) {
    let detail = "";
    try { detail = (await res.json()).detail; } catch { /* ignore */ }
    throw new Error(typeof detail === "string" && detail ? detail : `Lỗi ${res.status}`);
  }
  return res.json();
}
