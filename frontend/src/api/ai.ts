import { request } from "@/api/request";
import type {
  AiAgentExecuteRequest,
  AiAgentExecuteResponse,
  AiAgentTurnRequest,
  AiAgentTurnResponse,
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

export function aiAgentTurnApi(
  payload: AiAgentTurnRequest,
): Promise<AiAgentTurnResponse> {
  return request<AiAgentTurnResponse>({
    url: "/api/ai/agent/turn",
    method: "POST",
    data: payload,
    timeout: 90000,
    silentError: true,
  });
}

export function aiAgentExecuteApi(
  payload: AiAgentExecuteRequest,
): Promise<AiAgentExecuteResponse> {
  return request<AiAgentExecuteResponse>({
    url: "/api/ai/agent/execute",
    method: "POST",
    data: payload,
  });
}
