import { defineStore } from "pinia";

const CARE_MODE_STORAGE_KEY = "xs_care_mode";
const ONBOARDING_DISMISSED_KEY = "xs_onboarding_dismissed";

function readBoolStorage(key: string): boolean {
  try {
    const raw = uni.getStorageSync(key);
    return raw === true || raw === "1" || raw === "true";
  } catch {
    return false;
  }
}

function writeBoolStorage(key: string, val: boolean): void {
  try {
    uni.setStorageSync(key, val ? "1" : "0");
  } catch {
    // ignore storage errors
  }
}

export const useUiStore = defineStore("ui", {
  state: () => ({
    careMode: false,
    onboardingDismissed: false,
  }),

  actions: {
    hydrate(): void {
      this.careMode = readBoolStorage(CARE_MODE_STORAGE_KEY);
      this.onboardingDismissed = readBoolStorage(ONBOARDING_DISMISSED_KEY);
    },

    setCareMode(enabled: boolean): void {
      this.careMode = Boolean(enabled);
      writeBoolStorage(CARE_MODE_STORAGE_KEY, this.careMode);
    },

    toggleCareMode(): void {
      this.setCareMode(!this.careMode);
    },

    dismissOnboarding(): void {
      this.onboardingDismissed = true;
      writeBoolStorage(ONBOARDING_DISMISSED_KEY, true);
    },

    showOnboarding(): void {
      this.onboardingDismissed = false;
      writeBoolStorage(ONBOARDING_DISMISSED_KEY, false);
    },
  },
});
