<script setup lang="ts">
import { ref, watch } from "vue";
import { lookupBarcodeApi } from "@/api/catalog";
import { getRecognizeConfigApi, recognizeBoxApi } from "@/api/recognize";
import type { RecognizeConfigOut } from "@/api/types";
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
const recognizing = ref(false);
const recognizeStepText = ref("");
const barcodeInput = ref("");
const lookingUpBarcode = ref(false);

watch(
  () => recognizeStore.photoModalOpen,
  async (open) => {
    if (!open) return;
    try {
      recognizeConfig.value = await getRecognizeConfigApi();
    } catch {
      // keep default mock badge on error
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

async function runPhotoRecognition(
  imageBase64: string,
  previewThumb: string,
  mockSample?: string,
): Promise<void> {
  recognizing.value = true;
  recognizeStepText.value = "正在识别药盒文字…";
  const stageTimer = setTimeout(() => {
    if (recognizing.value) {
      recognizeStepText.value = "正在核对标准药品库…";
    }
  }, 450);

  try {
    const res = await recognizeBoxApi({
      image_base64: imageBase64,
      mock_sample: mockSample,
    });
    recognizeStore.setPhotoResult(previewThumb, res);
    recognizeStore.closePhotoModal();
    uni.navigateTo({ url: "/pages/recognize-confirm/index" });
  } catch {
    // error toast handled by request wrapper
  } finally {
    clearTimeout(stageTimer);
    recognizing.value = false;
    recognizeStepText.value = "";
  }
}

function choosePhotoAndRecognize(): void {
  uni.chooseImage({
    count: 1,
    sizeType: ["compressed", "original"],
    sourceType: ["album", "camera"],
    success: async (res) => {
      const path = res.tempFilePaths?.[0];
      if (!path) return;
      recognizing.value = true;
      recognizeStepText.value = "正在压缩优化药盒照片…";
      try {
        const compressed = await compressImageToBase64(path, 1280, 0.8);
        await runPhotoRecognition(compressed, compressed);
      } catch (err) {
        recognizing.value = false;
        recognizeStepText.value = "";
        uni.showToast({
          title: err instanceof Error ? err.message : "图片处理失败",
          icon: "none",
        });
      }
    },
  });
}

async function runMockDemoSample(
  sample: "eye_drop" | "blur_expiry" | "new_otc",
  title: string,
  subtitle: string,
): Promise<void> {
  const thumb = createMockDemoThumbnail(title, subtitle);
  await runPhotoRecognition(thumb, thumb, sample);
}

async function submitBarcodeLookup(codeArg?: string): Promise<void> {
  const code = (codeArg ?? barcodeInput.value).trim();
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
    @click.self="recognizeStore.closeIntakeSheet()"
  >
    <view class="sheet-panel xs-sheet-up">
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
            <text class="option-desc">自动提取药名与效期，150 种标准库核对防幻觉</text>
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
    @click.self="!recognizing && recognizeStore.closePhotoModal()"
  >
    <view class="modal-card xs-pop-in">
      <view class="modal-head-row">
        <text class="modal-title">拍照识药盒（防幻觉核对）</text>
        <text class="mode-pill">
          {{
            recognizeConfig.mode === "pipeline"
              ? "双模型流水线"
              : recognizeConfig.mode === "single"
                ? "单模型"
                : "Mock 演示"
          }}
        </text>
      </view>

      <view v-if="recognizing" class="progress-box">
        <text class="progress-title">{{ recognizeStepText }}</text>
        <text class="progress-sub">将先核对 150 条本地标准药库，再跳转人工确认页</text>
      </view>

      <template v-else>
        <text class="modal-desc">
          上传药盒正面/侧面清晰照片，系统自动压缩（长边 ≤1280px）并结合标准库生成结构化表单。
        </text>

        <button class="btn-primary modal-full-btn xs-pressable" @click="choosePhotoAndRecognize">
          选择 / 拍摄药盒照片
        </button>

        <view v-if="recognizeConfig.mode === 'mock'" class="mock-demo-box">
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

        <button class="btn-outline modal-close-btn" @click="recognizeStore.closePhotoModal()">
          关闭
        </button>
      </template>
    </view>
  </view>

  <!-- 69码扫码/调试弹窗 -->
  <view
    v-if="recognizeStore.barcodeModalOpen"
    class="modal-mask xs-mask-in"
    @click.self="!lookingUpBarcode && recognizeStore.closeBarcodeModal()"
  >
    <view class="modal-card xs-pop-in">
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
</template>

<style scoped>
.sheet-mask {
  position: fixed;
  inset: 0;
  z-index: 95;
  background-color: rgba(17, 24, 22, 0.5);
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.sheet-panel {
  width: 100%;
  max-width: 520px;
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
  inset: 0;
  z-index: 98;
  background-color: rgba(17, 24, 22, 0.52);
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

.progress-box {
  padding: 24px 12px;
  text-align: center;
  background-color: #F4F9F8;
  border: 1px solid #C2DED9;
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.progress-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.progress-sub {
  font-size: 12px;
  color: var(--text-secondary);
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
