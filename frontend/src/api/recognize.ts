import { request } from "@/api/request";
import type {
  ExpiryRefreshResponse,
  RecognizeBoxResponse,
  RecognizeConfigOut,
  SchedulerStatusOut,
} from "@/api/types";

export interface RecognizeBoxPayload {
  image_base64?: string;
  images_base64?: string[];
  filename?: string;
  mock_sample?: string;
}

export function getRecognizeConfigApi(): Promise<RecognizeConfigOut> {
  return request<RecognizeConfigOut>({
    url: "/api/recognize/config",
    method: "GET",
    silentError: true,
  });
}

export function recognizeBoxApi(
  payload: RecognizeBoxPayload,
): Promise<RecognizeBoxResponse> {
  return request<RecognizeBoxResponse>({
    url: "/api/recognize/box",
    method: "POST",
    data: payload,
  });
}

export function getSchedulerStatusApi(): Promise<SchedulerStatusOut> {
  return request<SchedulerStatusOut>({
    url: "/api/batches/scheduler-status",
    method: "GET",
    silentError: true,
  });
}

export function refreshExpiryStatusApi(): Promise<ExpiryRefreshResponse> {
  return request<ExpiryRefreshResponse>({
    url: "/api/batches/refresh-status",
    method: "POST",
  });
}
