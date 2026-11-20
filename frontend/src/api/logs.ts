import { request } from "@/api/request";
import type { UsageLogListResponse } from "@/api/types";

export interface UsageLogQuery {
  action_type?: string;
  med_id?: number;
  limit?: number;
  offset?: number;
}

export function listUsageLogsApi(
  query: UsageLogQuery = {},
): Promise<UsageLogListResponse> {
  return request<UsageLogListResponse>({
    url: "/api/logs",
    method: "GET",
    params: {
      action_type: query.action_type,
      med_id: query.med_id,
      limit: query.limit ?? 30,
      offset: query.offset ?? 0,
    },
  });
}
