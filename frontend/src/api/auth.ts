import { request } from "@/api/request";
import type {
  LoginPayload,
  RegisterPayload,
  TokenResponse,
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
