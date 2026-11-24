import { request } from "@/api/request";
import type {
  MedicationPlanCheckinPayload,
  MedicationPlanCheckinResponse,
  MedicationPlanCreatePayload,
  MedicationPlanOut,
  MedicationPlanUpdatePayload,
  TodayPlansSummaryOut,
} from "@/api/types";

export function getTodayPlansApi(
  includeInactive = false,
): Promise<TodayPlansSummaryOut> {
  return request<TodayPlansSummaryOut>({
    url: "/api/plans/today",
    method: "GET",
    params: includeInactive ? { include_inactive: true } : undefined,
  });
}

export function createPlanApi(
  payload: MedicationPlanCreatePayload,
): Promise<MedicationPlanOut> {
  return request<MedicationPlanOut>({
    url: "/api/plans",
    method: "POST",
    data: payload,
  });
}

export function updatePlanApi(
  planId: number,
  payload: MedicationPlanUpdatePayload,
): Promise<MedicationPlanOut> {
  return request<MedicationPlanOut>({
    url: `/api/plans/${planId}`,
    method: "PATCH",
    data: payload,
  });
}

export function deletePlanApi(planId: number): Promise<{ message: string }> {
  return request<{ message: string }>({
    url: `/api/plans/${planId}`,
    method: "DELETE",
  });
}

export function checkinPlanApi(
  planId: number,
  payload: MedicationPlanCheckinPayload = { deduct_stock: true },
): Promise<MedicationPlanCheckinResponse> {
  return request<MedicationPlanCheckinResponse>({
    url: `/api/plans/${planId}/checkin`,
    method: "POST",
    data: payload,
  });
}
