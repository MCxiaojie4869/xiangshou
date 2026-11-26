import { request } from "@/api/request";
import type {
  BatchBulkDiscardPayload,
  BatchBulkDiscardResponse,
  BatchCreatePayload,
  BatchDiscardPayload,
  BatchOpenPayload,
  BatchOut,
  BatchUpdatePayload,
  ExpiredBatchItemOut,
} from "@/api/types";

export function addBatchApi(
  medId: number,
  payload: BatchCreatePayload,
): Promise<BatchOut> {
  return request<BatchOut>({
    url: `/api/medicines/${medId}/batches`,
    method: "POST",
    data: payload,
  });
}

export function updateBatchApi(
  batchId: number,
  payload: BatchUpdatePayload,
): Promise<BatchOut> {
  return request<BatchOut>({
    url: `/api/batches/${batchId}`,
    method: "PUT",
    data: payload,
  });
}

export function openBatchApi(
  batchId: number,
  payload: BatchOpenPayload,
): Promise<BatchOut> {
  return request<BatchOut>({
    url: `/api/batches/${batchId}/open`,
    method: "POST",
    data: payload,
  });
}

export function discardBatchApi(
  batchId: number,
  payload: BatchDiscardPayload = {},
): Promise<BatchOut> {
  return request<BatchOut>({
    url: `/api/batches/${batchId}/discard`,
    method: "POST",
    data: payload,
  });
}

export function listExpiredBatchesApi(): Promise<ExpiredBatchItemOut[]> {
  return request<ExpiredBatchItemOut[]>({
    url: "/api/batches/expired",
    method: "GET",
  });
}

export function bulkDiscardBatchesApi(
  payload: BatchBulkDiscardPayload,
): Promise<BatchBulkDiscardResponse> {
  return request<BatchBulkDiscardResponse>({
    url: "/api/batches/batch-discard",
    method: "POST",
    data: payload,
  });
}
