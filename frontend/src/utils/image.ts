/**
 * Compress a local image path or data URL so the long edge is <= maxEdge
 * and output a JPEG base64 data URI (quality 0.8 by default).
 */
export function compressImageToBase64(
  filePath: string,
  maxEdge = 1280,
  quality = 0.8,
): Promise<string> {
  /* #ifdef H5 */
  return new Promise<string>((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      const srcW = img.naturalWidth || img.width || maxEdge;
      const srcH = img.naturalHeight || img.height || maxEdge;
      const longest = Math.max(srcW, srcH);
      const scale = longest > maxEdge ? maxEdge / longest : 1;
      const dstW = Math.max(1, Math.round(srcW * scale));
      const dstH = Math.max(1, Math.round(srcH * scale));

      const canvas = document.createElement("canvas");
      canvas.width = dstW;
      canvas.height = dstH;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        reject(new Error("浏览器画布初始化失败"));
        return;
      }
      ctx.drawImage(img, 0, 0, dstW, dstH);
      try {
        const dataUrl = canvas.toDataURL("image/jpeg", quality);
        resolve(dataUrl);
      } catch (err) {
        reject(err instanceof Error ? err : new Error("图片压缩失败"));
      }
    };
    img.onerror = () => reject(new Error("读取图片文件失败"));
    img.src = filePath;
  });
  /* #endif */

  /* #ifndef H5 */
  if (filePath.startsWith("data:image/")) {
    return Promise.resolve(filePath);
  }
  return new Promise<string>((resolve, reject) => {
    const fs = uni.getFileSystemManager();
    const readAsDataUrl = (targetPath: string) => {
      fs.readFile({
        filePath: targetPath,
        encoding: "base64",
        success: (res) => {
          const base64 = typeof res.data === "string" ? res.data : "";
          resolve(`data:image/jpeg;base64,${base64}`);
        },
        fail: () => reject(new Error("读取压缩图片失败")),
      });
    };

    uni.compressImage({
      src: filePath,
      quality: Math.round(quality * 100),
      compressedWidth: maxEdge,
      success: (res) => readAsDataUrl(res.tempFilePath || filePath),
      fail: () => readAsDataUrl(filePath),
    });
  });
  /* #endif */
}

/**
 * Create a crisp inline SVG data URI thumbnail representing a medicine box
 * for mock H5 demo verification when no physical photo is selected.
 */
export function createMockDemoThumbnail(
  title: string,
  subtitle: string,
): string {
  const safeTitle = title.replace(/[<>&"']/g, "");
  const safeSub = subtitle.replace(/[<>&"']/g, "");
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="480" height="280" viewBox="0 0 480 280">
  <rect width="480" height="280" rx="16" fill="#F2F7F5" stroke="#0D7A6F" stroke-width="3"/>
  <rect x="20" y="20" width="84" height="28" rx="14" fill="#0D7A6F"/>
  <text x="62" y="39" font-family="sans-serif" font-size="13" font-weight="bold" fill="#FFFFFF" text-anchor="middle">OTC</text>
  <text x="456" y="39" font-family="sans-serif" font-size="12" fill="#3C4D47" text-anchor="end">实拍药盒示意图</text>
  <text x="24" y="112" font-family="sans-serif" font-size="28" font-weight="bold" fill="#111816">${safeTitle}</text>
  <text x="24" y="152" font-family="sans-serif" font-size="16" fill="#3C4D47">${safeSub}</text>
  <rect x="24" y="196" width="432" height="54" rx="10" fill="#FFFFFF" stroke="#D2DDD8"/>
  <text x="40" y="228" font-family="sans-serif" font-size="14" fill="#B45309">请对照药盒钢印核对批号与包装有效期</text>
</svg>`;
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}
