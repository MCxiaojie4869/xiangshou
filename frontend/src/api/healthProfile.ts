import { request } from "@/api/request";
import type {
  EmergencyCardOut,
  HealthProfileCreatePayload,
  HealthProfileOut,
  HealthProfileUpdatePayload,
} from "@/api/types";

export function listHealthProfilesApi(): Promise<HealthProfileOut[]> {
  return request<HealthProfileOut[]>({
    url: "/api/health-profiles",
    method: "GET",
  });
}

export function createHealthProfileApi(
  payload: HealthProfileCreatePayload,
): Promise<HealthProfileOut> {
  return request<HealthProfileOut>({
    url: "/api/health-profiles",
    method: "POST",
    data: payload,
  });
}

export function updateHealthProfileApi(
  profileId: number,
  payload: HealthProfileUpdatePayload,
): Promise<HealthProfileOut> {
  return request<HealthProfileOut>({
    url: `/api/health-profiles/${profileId}`,
    method: "PATCH",
    data: payload,
  });
}

export function deleteHealthProfileApi(
  profileId: number,
): Promise<{ message: string }> {
  return request<{ message: string }>({
    url: `/api/health-profiles/${profileId}`,
    method: "DELETE",
  });
}

export function getEmergencyCardApi(
  profileId: number,
): Promise<EmergencyCardOut> {
  return request<EmergencyCardOut>({
    url: `/api/health-profiles/${profileId}/emergency-card`,
    method: "GET",
  });
}
