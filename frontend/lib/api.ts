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

/** The server's own error message when it sends one (e.g. a 429 explanation). */
export async function errorMessage(response: Response, fallback: string): Promise<string> {
  const body = await response.json().catch(() => ({}));
  return typeof body?.detail === "string" ? body.detail : fallback;
}

/** Create an anonymous account the first time it is needed. */
export async function ensureAccount(): Promise<void> {
  if (getToken()) return;
  const response = await fetch("/api/users", { method: "POST" });
  if (!response.ok) throw new Error(await errorMessage(response, "Couldn’t create an account."));
  window.localStorage.setItem(KEY, (await response.json()).token);
}
