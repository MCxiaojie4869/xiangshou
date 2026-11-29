<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from "vue";
import { lookupBarcodeApi } from "@/api/catalog";
import { getRecognizeConfigApi, recognizeBoxApi } from "@/api/recognize";
import type { RecognizeConfigOut } from "@/api/types";
import AiScanOverlay from "@/components/AiScanOverlay.vue";
import { useRecognizeStore } from "@/stores/recognize";
import { compressImageToBase64, createMockDemoThumbnail } from "@/utils/image";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const recognizeStore = useRecognizeStore();

const recognizeConfig = ref<RecognizeConfigOut>({
  mode: "mock",
  qwen_configured: false,
  deepseek_configured: false,
  barcode_api_configured: false,
});
const configLoaded = ref(false);
const selectedPhotos = ref<string[]>([]);
const photoBase64Map = new Map<string, string>();
const preparingPhotos = ref(false);
const recognizing = ref(false);
const scanElapsed = ref(0);
const scanStage = ref(0);
const scanPreview = ref("");
const scanCount = ref(1);
const scanTitle = ref("AI 正在扫描分析药盒…");

const barcodeInput = ref("");
const lookingUpBarcode = ref(false);

let elapsedTimer: ReturnType<typeof setInterval> | null = null;
let stageTimer1: ReturnType<typeof setTimeout> | null = null;
let stageTimer2: ReturnType<typeof setTimeout> | null = null;

const activeModeLabel = computed(() => {
  if (!configLoaded.value) return "AI 识别";
  if (recognizeConfig.value.mode === "pipeline") return "双模型流水线";
  if (recognizeConfig.value.mode === "single") return "单模型";
  return "Mock 演示";
});

function clearSelectedPhotos(): void {
  selectedPhotos.value = [];
  photoBase64Map.clear();
}

function handlePhotoMaskClose(): void {
  if (!recognizing.value && !preparingPhotos.value) {
    recognizeStore.closePhotoModal();
  }
}

function handleBarcodeMaskClose(): void {
  if (!lookingUpBarcode.value) {
    recognizeStore.closeBarcodeModal();
  }
}

function clearScanTimers(): void {
  if (elapsedTimer) {
    clearInterval(elapsedTimer);
    elapsedTimer = null;
  }
  if (stageTimer1) {
    clearTimeout(stageTimer1);
    stageTimer1 = null;
  }
  if (stageTimer2) {
    clearTimeout(stageTimer2);
    stageTimer2 = null;
  }
}

onUnmounted(() => {
  clearScanTimers();
});

watch(
  () => recognizeStore.photoModalOpen,
  async (open) => {
    if (!open) {
      if (!recognizing.value) {
        clearSelectedPhotos();
      }
      return;
    }
    try {
      recognizeConfig.value = await getRecognizeConfigApi();
    } catch {
      // keep default mock badge on error
    } finally {
      configLoaded.value = true;
    }
  },
);

function handleChoosePhoto(): void {
  recognizeStore.openPhotoModal();
}

function handleChooseScan(): void {
  recognizeStore.closeIntakeSheet();
  /* #ifdef H5 */
  barcodeInput.value = "";
  recognizeStore.openBarcodeModal();
  /* #endif */

  /* #ifndef H5 */
  uni.scanCode({
    scanType: ["barCode", "qrCode"],
    success: (res) => {
      if (res.result) {
        submitBarcodeLookup(res.result);
      }
    },
    fail: () => {
      barcodeInput.value = "";
      recognizeStore.openBarcodeModal();
    },
  });
  /* #endif */
}

function handleChooseManual(): void {
  recognizeStore.closeIntakeSheet();
  uni.navigateTo({ url: "/pages/medicine-form/index?mode=create" });
}

function startScanOverlay(
  preview: string,
  count: number,
  title = "AI 正在扫描分析药盒…",
): void {
  clearScanTimers();
  scanPreview.value = preview;
  scanCount.value = count;
  scanTitle.value = title;
  scanElapsed.value = 0;
  scanStage.value = 0;
  recognizing.value = true;

  elapsedTimer = setInterval(() => {
    scanElapsed.value += 1;
  }, 1000);
  stageTimer1 = setTimeout(() => {
    if (recognizing.value) scanStage.value = 1;
  }, 1500);
  stageTimer2 = setTimeout(() => {
    if (recognizing.value) scanStage.value = 2;
  }, 3500);
}

async function runPhotoRecognition(
  imagesBase64: string[],
  previewThumbs: string[],
  mockSample?: string,
): Promise<void> {
  startScanOverlay(
    previewThumbs[0] || "",
    imagesBase64.length,
    imagesBase64.length > 1
      ? `AI 正在联合扫描 ${imagesBase64.length} 面药盒…`
      : "AI 正在扫描分析药盒…",
  );

  try {
    const res = await recognizeBoxApi({
      images_base64: imagesBase64,
      mock_sample: mockSample,
    });
    recognizeStore.setPhotoResult(previewThumbs, res);
    uni.navigateTo({
      url: "/pages/recognize-confirm/index",
      complete: () => {
        clearScanTimers();
        recognizing.value = false;
        clearSelectedPhotos();
        recognizeStore.closePhotoModal();
      },
    });
  } catch {
    clearScanTimers();
    recognizing.value = false;
  }
}

function pickPhotos(): void {
  if (preparingPhotos.value || recognizing.value) return;
  const remaining = 3 - selectedPhotos.value.length;
  if (remaining <= 0) {
    uni.showToast({ title: "最多支持选择 3 张药盒照片", icon: "none" });
    return;
  }
  uni.chooseImage({
    count: remaining,
    sizeType: ["compressed", "original"],
    sourceType: ["album", "camera"],
    success: async (res) => {
      const rawPaths = Array.isArray(res.tempFilePaths)
        ? res.tempFilePaths
        : res.tempFilePaths
          ? [res.tempFilePaths]
          : [];
      const paths = rawPaths.slice(0, remaining);
      if (paths.length === 0) return;
      preparingPhotos.value = true;
      try {
        for (const p of paths) {
          if (selectedPhotos.value.length >= 3) break;
          const compressed = await compressImageToBase64(p, 1280, 0.8);
          let previewUrl = compressed;
          /* #ifndef H5 */
          previewUrl = p;
          /* #endif */
          if (!selectedPhotos.value.includes(previewUrl)) {
            photoBase64Map.set(previewUrl, compressed);
            selectedPhotos.value = [...selectedPhotos.value, previewUrl];
          }
        }
      } catch (err) {
        uni.showToast({
          title: err instanceof Error ? err.message : "图片处理失败",
          icon: "none",
        });
      } finally {
        preparingPhotos.value = false;
      }
    },
  });
}

function removeSelectedPhoto(idx: number): void {
  const removed = selectedPhotos.value[idx];
  if (removed) {
    photoBase64Map.delete(removed);
  }
  selectedPhotos.value = selectedPhotos.value.filter((_, i) => i !== idx);
}

function previewSelectedPhoto(idx: number): void {
  if (selectedPhotos.value.length === 0) return;
  uni.previewImage({
    urls: selectedPhotos.value,
    current: selectedPhotos.value[idx] || selectedPhotos.value[0],
  });
}

async function startSelectedRecognition(): Promise<void> {
  if (selectedPhotos.value.length === 0 || recognizing.value) return;
  const previews = [...selectedPhotos.value];
  const base64List = previews.map((p) => photoBase64Map.get(p) || p);
  await runPhotoRecognition(base64List, previews);
}

async function runMockDemoSample(
  sample: "eye_drop" | "blur_expiry" | "new_otc",
  title: string,
  subtitle: string,
): Promise<void> {
  const thumb = createMockDemoThumbnail(title, subtitle);
  let previews: string[] = [thumb];
  /* #ifndef H5 */
  previews = [];
  /* #endif */
  await runPhotoRecognition([thumb], previews, sample);
}

async function submitBarcodeLookup(codeArg?: string): Promise<void> {
  const code = (codeArg !== undefined ? codeArg : barcodeInput.value).trim();
  if (!code) {
    uni.showToast({ title: "请输入 69 条形码", icon: "none" });
    return;
  }
  lookingUpBarcode.value = true;
  try {
    const res = await lookupBarcodeApi(code);
    recognizeStore.setBarcodeResult(res);
    recognizeStore.closeBarcodeModal();
    uni.navigateTo({ url: "/pages/recognize-confirm/index" });
  } catch {
    // handled in request wrapper
  } finally {
    lookingUpBarcode.value = false;
  }
}
</script>

<template>
  <!-- 底部智能入库动作抽屉 -->
  <view
    v-if="recognizeStore.intakeSheetOpen"
    class="sheet-mask xs-mask-in"
    @click="recognizeStore.closeIntakeSheet()"
  >
    <view class="sheet-panel xs-sheet-up" @click.stop>
      <view class="sheet-handle" />
      <text class="sheet-title">选择智能入库方式</text>
      <text class="sheet-sub">支持 AI 识药盒防错核对、69 码秒查与手动建档</text>

      <view class="sheet-options">
        <view class="sheet-option xs-pressable" @click="handleChoosePhoto">
          <view class="option-icon-wrap icon-teal">
            <image src="/static/icons/act-camera.png" class="option-icon" mode="aspectFit" />
          </view>
          <view class="option-body">
            <view class="option-top">
              <text class="option-title">拍照识药盒</text>
              <text class="option-badge">AI 推荐</text>
            </view>
            <text class="option-desc">支持拍 1～3 面合并识别，1020 种标准库核对防幻觉</text>
          </view>
        </view>

        <view class="sheet-option xs-pressable" @click="handleChooseScan">
          <view class="option-icon-wrap icon-teal">
            <image src="/static/icons/act-scan.png" class="option-icon" mode="aspectFit" />
          </view>
          <view class="option-body">
            <text class="option-title">扫码查 69 码</text>
            <text class="option-desc">秒查家庭历史档案与标准库，自动沉淀新条码</text>
          </view>
        </view>

        <view class="sheet-option xs-pressable" @click="handleChooseManual">
          <view class="option-icon-wrap icon-soft">
            <image src="/static/icons/act-manual.png" class="option-icon" mode="aspectFit" />
          </view>
          <view class="option-body">
            <text class="option-title">手动建档录入</text>
            <text class="option-desc">自定义填写药名、位置、批次数量与开封有效天数</text>
          </view>
        </view>
      </view>

      <button class="btn-outline sheet-cancel-btn" @click="recognizeStore.closeIntakeSheet()">
        取消
      </button>
    </view>
  </view>

  <!-- 拍照识药盒弹窗 -->
  <view
    v-if="recognizeStore.photoModalOpen"
    class="modal-mask xs-mask-in"
    @click="handlePhotoMaskClose"
  >
    <view class="modal-card xs-pop-in" @click.stop>
      <view class="modal-head-row">
        <text class="modal-title">拍照识药盒（防幻觉核对）</text>
        <text class="mode-pill">{{ activeModeLabel }}</text>
      </view>

      <text class="modal-desc">
        建议拍正面药名 + 侧面有效期/条码，单张也可直接识别（最多 3 张）。
      </text>

      <!-- 未选照片时：简洁主按钮 -->
      <template v-if="selectedPhotos.length === 0">
        <button
          class="btn-primary modal-full-btn xs-pressable"
          :disabled="preparingPhotos || recognizing"
          @click="pickPhotos"
        >
          {{ preparingPhotos ? "正在处理照片..." : "拍照 / 选择药盒照片（可选 1～3 张）" }}
        </button>
      </template>

      <!-- 已选 1～3 张照片时：极简缩略图槽位 + 一键开始识别 -->
      <template v-else>
        <view class="photo-slot-grid">
          <view
            v-for="(src, idx) in selectedPhotos"
            :key="idx"
            class="photo-slot"
          >
            <image
              :src="src"
              mode="aspectFill"
              class="photo-thumb"
              @click="previewSelectedPhoto(idx)"
            />
            <view class="photo-index-pill">
              <text class="photo-index-text">图 {{ idx + 1 }}</text>
            </view>
            <view class="photo-remove" @click.stop="removeSelectedPhoto(idx)">
              <text class="photo-remove-text">×</text>
            </view>
          </view>

          <view
            v-if="selectedPhotos.length < 3"
            class="photo-add-slot xs-pressable"
            @click="pickPhotos"
          >
            <text class="photo-add-plus">+</text>
            <text class="photo-add-label">加拍另一面</text>
          </view>
        </view>

        <view class="selected-actions-row">
          <text class="clear-photos-link" @click="clearSelectedPhotos">
            清空重选
          </text>
          <text class="slot-count-tip">已选 {{ selectedPhotos.length }} / 3 张</text>
        </view>

        <button
          class="btn-primary modal-full-btn xs-pressable"
          :disabled="preparingPhotos || recognizing"
          @click="startSelectedRecognition"
        >
          开始 AI 识别（已选 {{ selectedPhotos.length }} 张）
        </button>
      </template>

      <view v-if="configLoaded && recognizeConfig.mode === 'mock'" class="mock-demo-box">
        <text class="mock-demo-title">答辩演示模拟样本（Mock 模式）：</text>
        <button
          class="mock-sample-btn xs-pressable"
          @click="
            runMockDemoSample(
              'eye_drop',
              '玻璃酸钠滴眼液 0.1%',
              '国药准字H20150001 · 开封28天有效',
            )
          "
        >
          演示①：玻璃酸钠滴眼液（含开封28天建议）
        </button>
        <button
          class="mock-sample-btn xs-pressable"
          @click="
            runMockDemoSample(
              'blur_expiry',
              '芬必得 布洛芬缓释胶囊',
              '钢印反光模糊 · 触发防幻觉红框核对',
            )
          "
        >
          演示②：芬必得钢印模糊（别名纠偏+防幻觉红框）
        </button>
        <button
          class="mock-sample-btn xs-pressable"
          @click="
            runMockDemoSample(
              'new_otc',
              '999 感冒灵颗粒 10g×9袋',
              '国药准字Z44021940 · 6901234561015',
            )
          "
        >
          演示③：999感冒灵（标准库新建药品）
        </button>
      </view>

      <button
        class="btn-outline modal-close-btn"
        :disabled="recognizing"
        @click="recognizeStore.closePhotoModal()"
      >
        关闭
      </button>
    </view>
  </view>

  <!-- 69码扫码/调试弹窗 -->
  <view
    v-if="recognizeStore.barcodeModalOpen"
    class="modal-mask xs-mask-in"
    @click="handleBarcodeMaskClose"
  >
    <view class="modal-card xs-pop-in" @click.stop>
      <text class="modal-title">69 条形码查重入库</text>
      <text class="modal-desc">
        依次检索家庭药箱历史 → 本地 150 条标准库 → 外部 API 缓存沉淀：
      </text>

      <input
        v-model="barcodeInput"
        class="modal-barcode-input"
        type="text"
        placeholder="输入 13 位 69 条形码（如 6901234561015）"
        @confirm="submitBarcodeLookup()"
      />

      <view class="barcode-presets">
        <text class="preset-label">快速测试 69 码：</text>
        <view class="preset-chips">
          <text class="preset-chip" @click="barcodeInput = '6901234560028'">
            6901234560028（家庭已有）
          </text>
          <text class="preset-chip" @click="barcodeInput = '6901234561015'">
            6901234561015（999感冒灵）
          </text>
          <text class="preset-chip" @click="barcodeInput = '6999999999999'">
            6999999999999（未命中）
          </text>
        </view>
      </view>

      <view class="modal-btn-row">
        <button class="btn-outline modal-half-btn" @click="recognizeStore.closeBarcodeModal()">
          取消
        </button>
        <button
          class="btn-primary modal-half-btn xs-pressable"
          :disabled="lookingUpBarcode"
          @click="submitBarcodeLookup()"
        >
          {{ lookingUpBarcode ? "查询中..." : "查询并核对入库" }}
        </button>
      </view>
    </view>
  </view>

  <!-- 激光扫描识别过渡浮层（请求未完成前持续展示） -->
  <AiScanOverlay
    :visible="recognizing"
    :preview-image="scanPreview"
    :image-count="scanCount"
    :mode-label="activeModeLabel"
    :title="scanTitle"
    :elapsed-seconds="scanElapsed"
    :active-stage="scanStage"
  />
</template>

<style scoped>
.sheet-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1090;
  background-color: rgba(17, 24, 22, 0.5);
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.sheet-panel {
  width: 100%;
  max-width: min(var(--app-max-width, 520px), 620px);
  background-color: #FFFFFF;
  border-radius: 20px 20px 0 0;
  padding: 10px 16px calc(18px + env(safe-area-inset-bottom));
  box-shadow: 0 -8px 28px rgba(17, 24, 22, 0.14);
}

.sheet-handle {
  width: 38px;
  height: 4px;
  border-radius: 999px;
  background-color: #D2DDD8;
  margin: 0 auto 12px;
}

.sheet-title {
  display: block;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-main);
}

.sheet-sub {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin: 2px 0 14px;
}

.sheet-options {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 14px;
}

.sheet-option {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  border-radius: 12px;
  background-color: #F7FAF9;
  border: 1px solid #DDE7E3;
  cursor: pointer;
}

.option-icon-wrap {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.icon-teal {
  background-color: var(--color-primary-soft);
}

.icon-soft {
  background-color: #EEF3F1;
}

.option-icon {
  width: 26px;
  height: 26px;
}

.option-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.option-top {
  display: flex;
  align-items: center;
  gap: 6px;
}

.option-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.option-badge {
  font-size: 10px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 1px 7px;
  border-radius: 999px;
}

.option-desc {
  font-size: 12px;
  color: var(--text-secondary);
}

.sheet-cancel-btn {
  width: 100%;
  height: 40px;
  line-height: 38px;
}

.modal-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1100;
  background-color: rgba(17, 24, 22, 0.56);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.modal-card {
  width: 100%;
  max-width: 440px;
  background-color: #FFFFFF;
  border-radius: 14px;
  padding: 18px;
  box-shadow: 0 12px 32px rgba(17, 24, 22, 0.18);
}

.modal-head-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.modal-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.mode-pill {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
  white-space: nowrap;
  flex-shrink: 0;
}

.modal-desc {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin: 6px 0 12px;
}

.photo-slot-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-bottom: 8px;
}

.photo-slot {
  position: relative;
  height: 88px;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid #C6DED8;
  background-color: #F4F9F8;
}

.photo-thumb {
  width: 100%;
  height: 100%;
  display: block;
}

.photo-index-pill {
  position: absolute;
  left: 4px;
  bottom: 4px;
  background-color: rgba(17, 24, 22, 0.65);
  border-radius: 999px;
  padding: 1px 6px;
}

.photo-index-text {
  font-size: 10px;
  font-weight: 700;
  color: #FFFFFF;
}

.photo-remove {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background-color: rgba(17, 24, 22, 0.72);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.photo-remove-text {
  font-size: 13px;
  font-weight: 700;
  color: #FFFFFF;
  line-height: 1;
}

.photo-add-slot {
  height: 88px;
  border-radius: 10px;
  border: 1.5px dashed #8BBDB4;
  background-color: #F4FAF8;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  cursor: pointer;
}

.photo-add-plus {
  font-size: 22px;
  font-weight: 700;
  color: var(--color-primary);
  line-height: 1;
}

.photo-add-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-primary-dark);
}

.selected-actions-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.clear-photos-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
  cursor: pointer;
}

.slot-count-tip {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.modal-full-btn {
  width: 100%;
  margin-bottom: 12px;
}

.mock-demo-box {
  background-color: #F8FAF9;
  border: 1px solid var(--border-line);
  border-radius: 10px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}

.mock-demo-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-secondary);
}

.mock-sample-btn {
  margin: 0;
  min-height: 36px;
  line-height: 1.4;
  padding: 6px 10px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-main);
  text-align: left;
}

.modal-close-btn {
  width: 100%;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
}

.modal-barcode-input {
  width: 100%;
  height: 40px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 9px;
  padding: 0 12px;
  font-size: 14px;
  margin-bottom: 10px;
}

.barcode-presets {
  margin-bottom: 14px;
}

.preset-label {
  display: block;
  font-size: 11px;
  color: var(--text-muted);
  margin-bottom: 6px;
}

.preset-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.preset-chip {
  font-size: 11px;
  font-weight: 600;
  padding: 4px 8px;
  border-radius: 999px;
  background-color: #EEF3F1;
  color: var(--text-secondary);
  cursor: pointer;
}

.modal-btn-row {
  display: flex;
  gap: 10px;
}

.modal-half-btn {
  flex: 1;
}
</style>
