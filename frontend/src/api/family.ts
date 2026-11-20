import { request } from "@/api/request";
import type {
  FamilyDetailOut,
  JoinFamilyPayload,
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

export function updateFamilyApi(payload: UpdateFamilyPayload): Promise<FamilyDetailOut> {
  return request<FamilyDetailOut>({
    url: "/api/family",
    method: "PATCH",
    data: payload,
  });
}
