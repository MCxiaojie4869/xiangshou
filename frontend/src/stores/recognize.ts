import { defineStore } from "pinia";
import type {
  BarcodeLookupResponse,
  RecognizeBoxResponse,
} from "@/api/types";

export const useRecognizeStore = defineStore("recognize", {
  state: () => ({
    sourceType: null as "photo" | "barcode" | null,
    previewImage: "",
    previewImages: [] as string[],
    recognizeResult: null as RecognizeBoxResponse | null,
    barcodeResult: null as BarcodeLookupResponse | null,
    // Global UI modal/sheet triggers shared across BottomNav FAB and Home cards
    intakeSheetOpen: false,
    photoModalOpen: false,
    barcodeModalOpen: false,
    safetyGuideOpen: false,
  }),

  actions: {
    setPhotoResult(
      preview: string | string[],
      result: RecognizeBoxResponse,
    ): void {
      const list = (Array.isArray(preview) ? preview : [preview]).filter(Boolean);
      this.sourceType = "photo";
      this.previewImages = list;
      this.previewImage = list[0] || "";
      this.recognizeResult = result;
      this.barcodeResult = null;
    },

    appendPreviewImage(image: string): void {
      const cleaned = image.trim();
      if (!cleaned) return;
      if (!this.previewImages.includes(cleaned) && this.previewImages.length < 4) {
        this.previewImages = [...this.previewImages, cleaned];
      }
      if (!this.previewImage) {
        this.previewImage = this.previewImages[0] || cleaned;
      }
    },

    setBarcodeResult(
      result: BarcodeLookupResponse,
      previewImage = "",
    ): void {
      this.sourceType = "barcode";
      this.previewImage = previewImage;
      this.previewImages = previewImage ? [previewImage] : [];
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
      this.previewImages = [];
      this.recognizeResult = null;
      this.barcodeResult = null;
    },
  },
});
