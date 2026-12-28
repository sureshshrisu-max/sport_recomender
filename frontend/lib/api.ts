const KEY = "fanforge.token";

export const getToken = () => window.localStorage.getItem(KEY);

/** Call the API with the stored token. A token the server no longer knows is dropped. */
export async function api(path: string, init: RequestInit = {}): Promise<Response> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`/api${path}`, { ...init, headers });
  if (response.status === 401 && token) {
    window.localStorage.removeItem(KEY);
    delete headers.Authorization;
    return fetch(`/api${path}`, { ...init, headers });
  }
  return response;
}

/** Create an anonymous account the first time it is needed. */
export async function ensureAccount(): Promise<void> {
  if (getToken()) return;
  const response = await fetch("/api/users", { method: "POST" });
  if (!response.ok) throw new Error("Couldn’t create an account.");
  window.localStorage.setItem(KEY, (await response.json()).token);
}
