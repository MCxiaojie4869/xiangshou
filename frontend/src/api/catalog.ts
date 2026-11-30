import { request } from "@/api/request";
import type {
  BarcodeLookupResponse,
  CatalogCandidateOut,
} from "@/api/types";

export function lookupBarcodeApi(code: string): Promise<BarcodeLookupResponse> {
  return request<BarcodeLookupResponse>({
    url: `/api/catalog/barcode/${encodeURIComponent(code.trim())}`,
    method: "GET",
  });
}

export function scanBarcodeImageApi(
  imageBase64: string,
): Promise<BarcodeLookupResponse> {
  return request<BarcodeLookupResponse>({
    url: "/api/catalog/barcode/scan-image",
    method: "POST",
    data: { image_base64: imageBase64 },
  });
}

export function searchCatalogApi(
  q: string,
  limit = 10,
): Promise<CatalogCandidateOut[]> {
  return request<CatalogCandidateOut[]>({
    url: "/api/catalog/search",
    method: "GET",
    params: { q, limit },
  });
}
