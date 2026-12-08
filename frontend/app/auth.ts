// Token + user live in localStorage. In production the website's own login should
// provide the token (signed with the shared CHAT_JWT_SECRET) instead of dev-login.
const API = process.env.NEXT_PUBLIC_API_BASE_URL;

export type AuthUser = { id: number; name: string };

export const getToken = (): string | null => {
  try { return localStorage.getItem("chatToken"); } catch { return null; }
};

export const getUser = (): AuthUser | null => {
  try { return JSON.parse(localStorage.getItem("chatUser") || "null"); } catch { return null; }
};

export const clearAuth = () => {
  localStorage.removeItem("chatToken");
  localStorage.removeItem("chatUser");
};

export const authHeaders = (): Record<string, string> => {
  const t = getToken();
  return t ? { Authorization: `Bearer ${t}` } : {};
};

export async function devLogin(code: string): Promise<AuthUser> {
  const res = await fetch(`${API}/auth/dev-login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code }),
  });
  if (!res.ok) throw new Error(res.status === 401 ? "Mã khách hàng không đúng" : "Đăng nhập thất bại");
  const data = await res.json();
  localStorage.setItem("chatToken", data.token);
  localStorage.setItem("chatUser", JSON.stringify(data.user));
  return data.user;
}

/** Anonymous visitor: the server mints a throwaway identity (no orders / profile). */
export async function guestLogin(shop = "default"): Promise<boolean> {
  try {
    const res = await fetch(`${API}/auth/guest`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ shop }) });
    if (!res.ok) return false;
    const data = await res.json();
    setSession(data.token, data.user);
    return true;
  } catch { return false; }
}

/** Read the claims of a token (display only; the server always re-verifies the signature). */
export function tokenClaims(token: string): { sub?: number; name?: string; exp?: number; shop?: string } | null {
  try {
    const b = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(decodeURIComponent(escape(atob(b))));
  } catch { return null; }
}

export function setSession(token: string, user: AuthUser) {
  localStorage.setItem("chatToken", token);
  localStorage.setItem("chatUser", JSON.stringify(user));
}
