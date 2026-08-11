import type {
  ApproveResponse,
  CreatePrResponse,
  Incident,
  InvestigationResult,
  LoginResponse,
  RunTestsResponse,
} from "./types";

const BASE_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? "/api";

const TOKEN_KEY = "ai_copilot_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");

  const token = getToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${BASE_URL}${path}`, { ...options, headers });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body && typeof body === "object" && "message" in body) {
        message = String((body as { message: unknown }).message);
      } else if (body && typeof body === "object" && "error" in body) {
        message = String((body as { error: unknown }).error);
      }
    } catch {
      // ignore non-JSON error bodies
    }
    throw new ApiError(res.status, message);
  }

  // Some endpoints may return an empty body.
  const text = await res.text();
  return (text ? JSON.parse(text) : {}) as T;
}

export const api = {
  login(username: string, password: string): Promise<LoginResponse> {
    return request<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
  },

  getIncidents(): Promise<Incident[]> {
    return request<Incident[]>("/incidents");
  },

  investigate(question: string): Promise<InvestigationResult> {
    return request<InvestigationResult>("/investigate", {
      method: "POST",
      body: JSON.stringify({ question }),
    });
  },

  runTests(patchId: string): Promise<RunTestsResponse> {
    return request<RunTestsResponse>(`/patches/${encodeURIComponent(patchId)}/run-tests`, {
      method: "POST",
    });
  },

  approve(patchId: string, approver: string): Promise<ApproveResponse> {
    return request<ApproveResponse>(`/patches/${encodeURIComponent(patchId)}/approve`, {
      method: "POST",
      body: JSON.stringify({ approver }),
    });
  },

  createPr(patchId: string): Promise<CreatePrResponse> {
    return request<CreatePrResponse>(`/patches/${encodeURIComponent(patchId)}/create-pr`, {
      method: "POST",
    });
  },
};

export { ApiError };
