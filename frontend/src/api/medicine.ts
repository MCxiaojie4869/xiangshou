import { request } from "@/api/request";
import type {
  CabinetAnalyticsOut,
  DashboardStatsOut,
  MedicineCreatePayload,
  MedicineDetailOut,
  MedicineListItem,
  MedicinePhotoUpdatePayload,
  MedicineUpdatePayload,
  RestockItemOut,
  TakeMedicinePayload,
  TakeMedicineResponse,
} from "@/api/types";

export interface MedicineListQuery {
  keyword?: string;
  category?: string;
  location?: string;
  target_group?: string;
  status?: string;
}

export function getDashboardApi(): Promise<DashboardStatsOut> {
  return request<DashboardStatsOut>({
    url: "/api/medicines/dashboard",
    method: "GET",
  });
}

export function getRestockListApi(): Promise<RestockItemOut[]> {
  return request<RestockItemOut[]>({
    url: "/api/medicines/restock",
    method: "GET",
  });
}

export function getCabinetAnalyticsApi(): Promise<CabinetAnalyticsOut> {
  return request<CabinetAnalyticsOut>({
    url: "/api/medicines/analytics",
    method: "GET",
  });
}

export function listMedicinesApi(
  query: MedicineListQuery = {},
): Promise<MedicineListItem[]> {
  return request<MedicineListItem[]>({
    url: "/api/medicines",
    method: "GET",
    params: {
      keyword: query.keyword,
      category: query.category,
      location: query.location,
      target_group: query.target_group,
      status: query.status,
    },
  });
}

export function createMedicineApi(
  payload: MedicineCreatePayload,
): Promise<MedicineDetailOut> {
  return request<MedicineDetailOut>({
    url: "/api/medicines",
    method: "POST",
    data: payload,
  });
}

export function getMedicineDetailApi(medId: number): Promise<MedicineDetailOut> {
  return request<MedicineDetailOut>({
    url: `/api/medicines/${medId}`,
    method: "GET",
  });
}

export function updateMedicineApi(
  medId: number,
  payload: MedicineUpdatePayload,
): Promise<MedicineDetailOut> {
  return request<MedicineDetailOut>({
    url: `/api/medicines/${medId}`,
    method: "PUT",
    data: payload,
  });
}

export function deleteMedicineApi(medId: number): Promise<{ message: string }> {
  return request<{ message: string }>({
    url: `/api/medicines/${medId}`,
    method: "DELETE",
  });
}

export function takeMedicineApi(
  medId: number,
  payload: TakeMedicinePayload,
): Promise<TakeMedicineResponse> {
  return request<TakeMedicineResponse>({
    url: `/api/medicines/${medId}/take`,
    method: "POST",
    data: payload,
  });
}

export function uploadMedicinePhotoApi(
  imageBase64: string,
): Promise<{ image_url: string }> {
  return request<{ image_url: string }>({
    url: "/api/medicines/upload-photo",
    method: "POST",
    data: { image_base64: imageBase64 },
  });
}

export function updateMedicinePhotoApi(
  medId: number,
  payload: MedicinePhotoUpdatePayload,
): Promise<MedicineDetailOut> {
  return request<MedicineDetailOut>({
    url: `/api/medicines/${medId}/photo`,
    method: "PUT",
    data: payload,
  });
}
