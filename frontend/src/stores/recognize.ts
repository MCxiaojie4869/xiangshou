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
    // Global UI modal/sheet triggers shared across BottomNav FAB and Home cards
    intakeSheetOpen: false,
    photoModalOpen: false,
    barcodeModalOpen: false,
    safetyGuideOpen: false,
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

    openIntakeSheet(): void {
      this.intakeSheetOpen = true;
    },

    closeIntakeSheet(): void {
      this.intakeSheetOpen = false;
    },

    toggleIntakeSheet(): void {
      this.intakeSheetOpen = !this.intakeSheetOpen;
    },

    openPhotoModal(): void {
      this.intakeSheetOpen = false;
      this.photoModalOpen = true;
    },

    closePhotoModal(): void {
      this.photoModalOpen = false;
    },

    openBarcodeModal(): void {
      this.intakeSheetOpen = false;
      this.barcodeModalOpen = true;
    },

    closeBarcodeModal(): void {
      this.barcodeModalOpen = false;
    },

    openSafetyGuide(): void {
      this.safetyGuideOpen = true;
    },

    closeSafetyGuide(): void {
      this.safetyGuideOpen = false;
    },

    clear(): void {
      this.sourceType = null;
      this.previewImage = "";
      this.recognizeResult = null;
      this.barcodeResult = null;
    },
  },
});
