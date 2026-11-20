import { defineStore } from "pinia";
import type {
  BarcodeLookupResponse,
  RecognizeBoxResponse,
} from "@/api/types";

export const useRecognizeStore = defineStore("recognize", {
  state: () => ({
    sourceType: null as "photo" | "barcode" | null,
    previewImage: "",
    recognizeResult: null as RecognizeBoxResponse | null,
    barcodeResult: null as BarcodeLookupResponse | null,
  }),

  actions: {
    setPhotoResult(previewImage: string, result: RecognizeBoxResponse): void {
      this.sourceType = "photo";
      this.previewImage = previewImage;
      this.recognizeResult = result;
      this.barcodeResult = null;
    },

    setBarcodeResult(
      result: BarcodeLookupResponse,
      previewImage = "",
    ): void {
      this.sourceType = "barcode";
      this.previewImage = previewImage;
      this.barcodeResult = result;
      this.recognizeResult = null;
    },

    clear(): void {
      this.sourceType = null;
      this.previewImage = "";
      this.recognizeResult = null;
      this.barcodeResult = null;
    },
  },
});
