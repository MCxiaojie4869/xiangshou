import { request } from "@/api/request";
import type {
  FamilyDetailOut,
  JoinFamilyPayload,
  LeaveFamilyPayload,
  TransferAdminPayload,
  UpdateFamilyPayload,
} from "@/api/types";

export function getFamilyApi(): Promise<FamilyDetailOut> {
  return request<FamilyDetailOut>({
    url: "/api/family",
    method: "GET",
  });
}

export function joinFamilyApi(payload: JoinFamilyPayload): Promise<FamilyDetailOut> {
  return request<FamilyDetailOut>({
    url: "/api/family/join",
    method: "POST",
    data: payload,
  });
}

export function leaveFamilyApi(
  payload: LeaveFamilyPayload = {},
): Promise<FamilyDetailOut> {
  return request<FamilyDetailOut>({
    url: "/api/family/leave",
    method: "POST",
    data: payload,
  });
}

export function resetInviteCodeApi(): Promise<FamilyDetailOut> {
  return request<FamilyDetailOut>({
    url: "/api/family/reset-invite-code",
    method: "POST",
  });
}

export function transferAdminApi(
  payload: TransferAdminPayload,
): Promise<FamilyDetailOut> {
  return request<FamilyDetailOut>({
    url: "/api/family/transfer-admin",
    method: "POST",
    data: payload,
  });
}

export function removeFamilyMemberApi(userId: number): Promise<FamilyDetailOut> {
  return request<FamilyDetailOut>({
    url: `/api/family/members/${userId}`,
    method: "DELETE",
  });
}

export function updateFamilyApi(payload: UpdateFamilyPayload): Promise<FamilyDetailOut> {
  return request<FamilyDetailOut>({
    url: "/api/family",
    method: "PATCH",
    data: payload,
  });
}
