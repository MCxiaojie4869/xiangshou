export function shouldShowHomeFallback(): boolean {
  try {
    if (typeof getCurrentPages === "function") {
      const pages = getCurrentPages();
      return !Array.isArray(pages) || pages.length <= 1;
    }
  } catch {
    // ignore runtime fallback
  }
  return false;
}

export function goHomeFallback(url = "/pages/home/index"): void {
  uni.reLaunch({ url });
}
