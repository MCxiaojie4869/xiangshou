import { request } from "@/api/request";
import type {
  FamilyDetailOut,
  JoinFamilyPayload,
  LeaveFamilyPayload,
  LocationPhotoOut,
  LocationPhotoUpsertPayload,
  SystemStatusOut,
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

export function getSystemStatusApi(): Promise<SystemStatusOut> {
  return request<SystemStatusOut>({
    url: "/api/family/system-status",
    method: "GET",
  });
}

export function updateFamilyPreferencesApi(
  warningDays: number,
): Promise<SystemStatusOut> {
  return request<SystemStatusOut>({
    url: "/api/family/preferences",
    method: "PUT",
    data: { warning_days: warningDays },
  });
}

export function listLocationPhotosApi(): Promise<LocationPhotoOut[]> {
  return request<LocationPhotoOut[]>({
    url: "/api/family/location-photos",
    method: "GET",
  });
}

export function upsertLocationPhotoApi(
  payload: LocationPhotoUpsertPayload,
): Promise<LocationPhotoOut> {
  return request<LocationPhotoOut>({
    url: "/api/family/location-photos",
    method: "PUT",
    data: payload,
  });
}

export function deleteLocationPhotoApi(
  locationName: string,
): Promise<{ message: string }> {
  return request<{ message: string }>({
    url: "/api/family/location-photos",
    method: "DELETE",
    params: { location_name: locationName },
  });
}
