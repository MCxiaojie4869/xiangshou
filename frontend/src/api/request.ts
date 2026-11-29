export const TOKEN_STORAGE_KEY = "xiangshou_token";
export const REFRESH_TOKEN_STORAGE_KEY = "xiangshou_refresh_token";
export const USER_STORAGE_KEY = "xiangshou_user";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export function resolveMediaUrl(url: string | null | undefined): string {
  const cleaned = (url || "").trim();
  if (!cleaned) return "";
  if (
    cleaned.startsWith("http://") ||
    cleaned.startsWith("https://") ||
    cleaned.startsWith("data:") ||
    cleaned.startsWith("blob:") ||
    cleaned.startsWith("/static/")
  ) {
    return cleaned;
  }
  return cleaned.startsWith("/") ? `${API_BASE_URL}${cleaned}` : `${API_BASE_URL}/${cleaned}`;
}

let isRedirectingToLogin = false;
let refreshPromise: Promise<string | null> | null = null;

export interface RequestOptions {
  url: string;
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  data?: unknown;
  params?: Record<string, string | number | boolean | null | undefined>;
  skipAuth?: boolean;
  silentError?: boolean;
  timeout?: number;
  _retryAfterRefresh?: boolean;
}

function getClientTypeHeader(): string {
  /* #ifdef H5 */
  return "H5";
  /* #endif */
  /* #ifndef H5 */
  return "mp-weixin";
  /* #endif */
}

function buildUrl(
  path: string,
  params?: Record<string, string | number | boolean | null | undefined>,
): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const base = `${API_BASE_URL}${normalizedPath}`;
  if (!params) return base;
  const entries = Object.entries(params).filter(
    ([, val]) => val !== undefined && val !== null && val !== "",
  );
  if (entries.length === 0) return base;
  const qs = entries
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
    .join("&");
  return base.includes("?") ? `${base}&${qs}` : `${base}?${qs}`;
}

function extractErrorMessage(data: unknown, statusCode: number): string {
  if (typeof data === "string" && data.trim()) {
    return data.trim();
  }
  if (data && typeof data === "object" && "detail" in data) {
    const detail = (data as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail.trim();
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0];
      if (first && typeof first === "object" && "msg" in first) {
        return String((first as { msg: unknown }).msg);
      }
    }
  }
  return `请求失败（状态码 ${statusCode}）`;
}

export function clearAuthStorage(): void {
  try {
    uni.removeStorageSync(TOKEN_STORAGE_KEY);
    uni.removeStorageSync(REFRESH_TOKEN_STORAGE_KEY);
    uni.removeStorageSync(USER_STORAGE_KEY);
  } catch {
    // ignore storage errors
  }
}

function tryRefreshAccessToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;
  const refreshToken = uni.getStorageSync(REFRESH_TOKEN_STORAGE_KEY) as
    | string
    | undefined;
  if (!refreshToken) {
    return Promise.resolve(null);
  }

  refreshPromise = new Promise<string | null>((resolve) => {
    uni.request({
      url: buildUrl("/api/auth/refresh"),
      method: "POST",
      data: { refresh_token: refreshToken },
      header: {
        "Content-Type": "application/json",
        "X-Client-Type": getClientTypeHeader(),
      },
      success: (res) => {
        if (
          res.statusCode === 200 &&
          res.data &&
          typeof res.data === "object" &&
          "access_token" in res.data
        ) {
          const payload = res.data as {
            access_token: string;
            refresh_token?: string;
            user?: unknown;
          };
          uni.setStorageSync(TOKEN_STORAGE_KEY, payload.access_token);
          if (payload.refresh_token) {
            uni.setStorageSync(REFRESH_TOKEN_STORAGE_KEY, payload.refresh_token);
          }
          if (payload.user) {
            uni.setStorageSync(USER_STORAGE_KEY, JSON.stringify(payload.user));
          }
          resolve(payload.access_token);
          return;
        }
        resolve(null);
      },
      fail: () => resolve(null),
    });
  }).finally(() => {
    refreshPromise = null;
  });

  return refreshPromise;
}

export function request<T>(options: RequestOptions): Promise<T> {
  const method = options.method || "GET";
  const url = buildUrl(options.url, options.params);
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-Client-Type": getClientTypeHeader(),
  };

  if (!options.skipAuth) {
    const token = uni.getStorageSync(TOKEN_STORAGE_KEY) as string | undefined;
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }

  let requestMethod = method;
  /* #ifndef H5 */
  if (requestMethod === "PATCH") {
    requestMethod = "POST";
    headers["X-HTTP-Method-Override"] = "PATCH";
  }
  /* #endif */

  return new Promise<T>((resolve, reject) => {
    uni.request({
      url,
      method: requestMethod as UniApp.RequestOptions["method"],
      data: options.data as UniApp.RequestOptions["data"],
      header: headers,
      ...(options.timeout ? { timeout: options.timeout } : {}),
      success: async (res) => {
        const statusCode = res.statusCode ?? 0;
        if (statusCode >= 200 && statusCode < 300) {
          resolve(res.data as T);
          return;
        }

        if (statusCode === 401 && !options.skipAuth) {
          if (!options._retryAfterRefresh && options.url !== "/api/auth/refresh") {
            const nextToken = await tryRefreshAccessToken();
            if (nextToken) {
              request<T>({ ...options, _retryAfterRefresh: true })
                .then(resolve)
                .catch(reject);
              return;
            }
          }

          clearAuthStorage();
          if (!isRedirectingToLogin) {
            isRedirectingToLogin = true;
            uni.showToast({
              title: "登录已过期，请重新登录",
              icon: "none",
            });
            setTimeout(() => {
              uni.reLaunch({ url: "/pages/login/index" });
            }, 150);
            setTimeout(() => {
              isRedirectingToLogin = false;
            }, 1000);
          }
          reject(new Error("登录已过期，请重新登录"));
          return;
        }

        const msg = extractErrorMessage(res.data, statusCode);
        if (!options.silentError) {
          uni.showToast({ title: msg, icon: "none", duration: 2500 });
        }
        reject(new Error(msg));
      },
      fail: (err) => {
        const msg = err?.errMsg
          ? "网络连接失败，请确认后端服务已启动"
          : "网络请求失败";
        if (!options.silentError) {
          uni.showToast({ title: msg, icon: "none", duration: 2500 });
        }
        reject(new Error(msg));
      },
    });
  });
}
