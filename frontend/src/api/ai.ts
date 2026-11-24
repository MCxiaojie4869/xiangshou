import { request } from "@/api/request";
import type {
  AiCabinetReportResponse,
  AiChatRequest,
  AiChatResponse,
  AiReadLeafletRequest,
  AiReadLeafletResponse,
  AiSafetyCheckRequest,
  AiSafetyCheckResponse,
} from "@/api/types";

export function aiChatApi(payload: AiChatRequest): Promise<AiChatResponse> {
  return request<AiChatResponse>({
    url: "/api/ai/chat",
    method: "POST",
    data: payload,
  });
}

export function aiSafetyCheckApi(
  payload: AiSafetyCheckRequest,
): Promise<AiSafetyCheckResponse> {
  return request<AiSafetyCheckResponse>({
    url: "/api/ai/safety-check",
    method: "POST",
    data: payload,
  });
}

export function aiReadLeafletApi(
  payload: AiReadLeafletRequest,
): Promise<AiReadLeafletResponse> {
  return request<AiReadLeafletResponse>({
    url: "/api/ai/read-leaflet",
    method: "POST",
    data: payload,
  });
}

export function aiCabinetReportApi(): Promise<AiCabinetReportResponse> {
  return request<AiCabinetReportResponse>({
    url: "/api/ai/cabinet-report",
    method: "POST",
    data: {},
  });
}
