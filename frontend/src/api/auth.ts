import { request } from "@/api/request";
import type {
  ChangePasswordPayload,
  LoginPayload,
  RegisterPayload,
  TokenResponse,
  UpdateProfilePayload,
  UserOut,
} from "@/api/types";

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
): Promise<{ message: string }> {
  return request<{ message: string }>({
    url: "/api/auth/change-password",
    method: "POST",
    data: payload,
  });
}
