export const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';

const SESSION_KEY = 'officer-session-binding';

export function getSessionBinding() {
  return sessionStorage.getItem(SESSION_KEY);
}

export function setSessionBinding(binding: string | null) {
  if (binding) sessionStorage.setItem(SESSION_KEY, binding);
  else sessionStorage.removeItem(SESSION_KEY);
}

export class ApiClient {
  private static async send(endpoint: string, init: RequestInit = {}): Promise<Response> {
    const publicRequest = endpoint === '/auth/login' || endpoint === '/health';
    const binding = publicRequest ? null : getSessionBinding();
    if (!publicRequest && !binding) {
      throw Object.assign(new Error('Sign in to continue'), { status: 401 });
    }

    const headers = new Headers(init.headers);
    if (binding) headers.set('X-Officer-Session', binding);
    if (binding && init.method && init.method !== 'GET') {
      const match = document.cookie.match(/(?:^|;\s*)__Host-officer_csrf=([^;]+)/) ??
        document.cookie.match(/(?:^|;\s*)officer_csrf=([^;]+)/);
      if (match) headers.set('X-CSRF-Token', match[1]);
    }

    const response = await fetch(BASE_URL + endpoint, {
      ...init, headers, credentials: 'include', cache: 'no-store',
    });
    if (!publicRequest && binding !== getSessionBinding()) {
      throw Object.assign(new Error('Your session changed. Sign in to continue.'), { status: 401 });
    }
    if (binding && (response.status === 401 || (endpoint === '/users/me' && response.status === 403))) {
      setSessionBinding(null);
      window.dispatchEvent(new Event('officer-session-invalid'));
    }
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      const detail = error.detail || response.statusText;
      throw Object.assign(new Error(detail), { status: response.status, detail });
    }
    return response;
  }

  static async getBlob(endpoint: string, headers?: HeadersInit): Promise<Blob> {
    return (await this.send(endpoint, { headers })).blob();
  }

  static async getPdf(endpoint: string): Promise<Blob> {
    const response = await this.send(endpoint, { headers: { Accept: 'application/pdf' } });
    if (response.headers.get('content-type')?.split(';')[0] !== 'application/pdf') {
      throw new Error('The source endpoint did not return a PDF.');
    }
    return response.blob();
  }

  static async get<T>(endpoint: string, params?: Record<string, any>, signal?: AbortSignal): Promise<T> {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(params ?? {})) {
      if (value !== undefined && value !== null) query.set(key, String(value));
    }
    const path = query.size ? endpoint + '?' + query.toString() : endpoint;
    return (await this.send(path, { signal })).json();
  }

  private static async request<T>(
    method: string, endpoint: string, data?: unknown, customHeaders?: HeadersInit,
  ): Promise<T> {
    const headers = new Headers(customHeaders);
    let body: BodyInit | undefined;
    if (data instanceof FormData || data instanceof URLSearchParams) body = data;
    else if (data !== undefined) {
      headers.set('Content-Type', 'application/json');
      body = JSON.stringify(data);
    }
    const response = await this.send(endpoint, { method, headers, body });
    return response.status === 204 ? {} as T : response.json();
  }

  static post<T>(endpoint: string, data?: unknown, headers?: HeadersInit): Promise<T> {
    return this.request<T>('POST', endpoint, data, headers);
  }

  static put<T>(endpoint: string, data?: unknown, headers?: HeadersInit): Promise<T> {
    return this.request<T>('PUT', endpoint, data, headers);
  }

  static patch<T>(endpoint: string, data?: unknown, headers?: HeadersInit): Promise<T> {
    return this.request<T>('PATCH', endpoint, data, headers);
  }

  static delete<T>(endpoint: string, data?: unknown, headers?: HeadersInit): Promise<T> {
    return this.request<T>('DELETE', endpoint, data, headers);
  }
}
