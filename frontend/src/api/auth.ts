import { request } from "@/api/request";
import type {
  BindContactPayload,
  CaptchaResponse,
  ChangePasswordPayload,
  LoginCodePayload,
  LoginLogOut,
  LoginPayload,
  RegisterPayload,
  ResetPasswordPayload,
  SendCodePayload,
  SendCodeResponse,
  TokenResponse,
  UpdateProfilePayload,
  UserOut,
} from "@/api/types";

export function getCaptchaApi(): Promise<CaptchaResponse> {
  return request<CaptchaResponse>({
    url: "/api/auth/captcha",
    method: "GET",
    skipAuth: true,
    silentError: true,
  });
}

export function registerApi(payload: RegisterPayload): Promise<TokenResponse> {
  return request<TokenResponse>({
    url: "/api/auth/register",
    method: "POST",
    data: payload,
    skipAuth: true,
  });
}

export function loginApi(payload: LoginPayload): Promise<TokenResponse> {
  return request<TokenResponse>({
    url: "/api/auth/login",
    method: "POST",
    data: payload,
    skipAuth: true,
  });
}

export function logoutApi(refreshToken?: string): Promise<{ message: string }> {
  return request<{ message: string }>({
    url: "/api/auth/logout",
    method: "POST",
    data: refreshToken ? { refresh_token: refreshToken } : {},
    silentError: true,
  });
}

export function sendCodeApi(payload: SendCodePayload): Promise<SendCodeResponse> {
  return request<SendCodeResponse>({
    url: "/api/auth/send-code",
    method: "POST",
    data: payload,
    skipAuth: true,
  });
}

export function loginCodeApi(payload: LoginCodePayload): Promise<TokenResponse> {
  return request<TokenResponse>({
    url: "/api/auth/login-code",
    method: "POST",
    data: payload,
    skipAuth: true,
  });
}

export function resetPasswordApi(
  payload: ResetPasswordPayload,
): Promise<{ message: string }> {
  return request<{ message: string }>({
    url: "/api/auth/reset-password",
    method: "POST",
    data: payload,
    skipAuth: true,
  });
}

export function bindContactApi(payload: BindContactPayload): Promise<UserOut> {
  return request<UserOut>({
    url: "/api/auth/bind-contact",
    method: "POST",
    data: payload,
  });
}

export function getLoginLogsApi(): Promise<LoginLogOut[]> {
  return request<LoginLogOut[]>({
    url: "/api/auth/login-logs",
    method: "GET",
  });
}

export function getMeApi(silentError = false): Promise<UserOut> {
  return request<UserOut>({
    url: "/api/auth/me",
    method: "GET",
    silentError,
  });
}

export function updateProfileApi(
  payload: UpdateProfilePayload,
): Promise<UserOut> {
  return request<UserOut>({
    url: "/api/auth/me",
    method: "PATCH",
    data: payload,
  });
}

export function changePasswordApi(
  payload: ChangePasswordPayload,
): Promise<{
  message: string;
  access_token?: string;
  refresh_token?: string;
  expires_in?: number;
}> {
  return request<{
    message: string;
    access_token?: string;
    refresh_token?: string;
    expires_in?: number;
  }>({
    url: "/api/auth/change-password",
    method: "POST",
    data: payload,
  });
}

export function deactivateAccountApi(
  password: string,
): Promise<{ message: string }> {
  return request<{ message: string }>({
    url: "/api/auth/deactivate",
    method: "POST",
    data: { password },
  });
}
