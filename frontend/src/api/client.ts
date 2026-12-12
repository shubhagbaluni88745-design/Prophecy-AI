const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export function getStoredToken(): string | null {
  return localStorage.getItem("prophecy_access_token");
}

export function setStoredAuth(token: string | null, user: unknown | null): void {
  if (token) {
    localStorage.setItem("prophecy_access_token", token);
  } else {
    localStorage.removeItem("prophecy_access_token");
  }
  if (user) {
    localStorage.setItem("prophecy_user", JSON.stringify(user));
  } else {
    localStorage.removeItem("prophecy_user");
  }
}

async function authorizedRequest(path: string, options: RequestInit = {}): Promise<Response> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };
  if (options.body !== undefined && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!resp.ok) {
    if (resp.status === 401 && token && !path.startsWith("/auth/")) {
      setStoredAuth(null, null);
    }
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = await resp.json();
      detail = errBody.detail || JSON.stringify(errBody);
    } catch {
      // keep default status
    }
    throw new Error(detail);
  }
  return resp;
}

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const resp = await authorizedRequest(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers as Record<string, string> | undefined),
    },
  });
  return resp.json() as Promise<T>;
}

export async function apiFetchBlob(path: string, options: RequestInit = {}): Promise<Blob> {
  const resp = await authorizedRequest(path, options);
  return resp.blob();
}

export function formatINR(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value >= 10000000) {
    return `₹${(value / 10000000).toFixed(2)} Cr`;
  }
  if (value >= 100000) {
    return `₹${(value / 100000).toFixed(2)} L`;
  }
  return `₹${Math.round(value).toLocaleString("en-IN")}`;
}

export function formatPSF(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `₹${Math.round(value).toLocaleString("en-IN")}/sqft`;
}
