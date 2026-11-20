<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { lookupBarcodeApi } from "@/api/catalog";
import { getRecognizeConfigApi, recognizeBoxApi } from "@/api/recognize";
import type { MedicineListItem, RecognizeConfigOut } from "@/api/types";
import BottomNav from "@/components/BottomNav.vue";
import EmptyState from "@/components/EmptyState.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useRecognizeStore } from "@/stores/recognize";
import { useUserStore } from "@/stores/user";
import { TARGET_GROUPS, formatQty, formatRemainingText } from "@/utils/format";
import { compressImageToBase64, createMockDemoThumbnail } from "@/utils/image";

const userStore = useUserStore();
const medicineStore = useMedicineStore();
const recognizeStore = useRecognizeStore();

const ready = ref(false);
let searchTimer: ReturnType<typeof setTimeout> | null = null;

// Smart intake modals
const showPhotoModal = ref(false);
const showBarcodeModal = ref(false);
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

const categoryOptions = computed(() => [
  "全部分类",
  ...(medicineStore.dashboard?.categories || []),
]);
const locationOptions = computed(() => [
  "全部位置",
  ...(medicineStore.dashboard?.locations || []),
]);

const categoryIndex = computed(() => {
  if (!medicineStore.category) return 0;
  const idx = categoryOptions.value.indexOf(medicineStore.category);
  return idx >= 0 ? idx : 0;
});

const locationIndex = computed(() => {
  if (!medicineStore.location) return 0;
  const idx = locationOptions.value.indexOf(medicineStore.location);
  return idx >= 0 ? idx : 0;
});

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  ready.value = true;
  try {
    await medicineStore.refreshHome();
  } catch {
    // error toast handled by request wrapper
  }
});

function handleKeywordInput(): void {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    medicineStore.fetchMedicines();
  }, 300);
}

function clearKeyword(): void {
  medicineStore.keyword = "";
  medicineStore.fetchMedicines();
}

function toggleStatusFilter(status: string): void {
  if (!status) {
    medicineStore.statusFilter = "";
  } else {
    medicineStore.statusFilter =
      medicineStore.statusFilter === status ? "" : status;
  }
  medicineStore.fetchMedicines();
}

function selectTargetGroup(group: string): void {
  medicineStore.targetGroup =
    medicineStore.targetGroup === group ? "" : group;
  medicineStore.fetchMedicines();
}

function onCategoryChange(e: { detail: { value: string | number } }): void {
  const idx = Number(e.detail.value);
  medicineStore.category = idx === 0 ? "" : categoryOptions.value[idx] || "";
  medicineStore.fetchMedicines();
}

function onLocationChange(e: { detail: { value: string | number } }): void {
  const idx = Number(e.detail.value);
  medicineStore.location = idx === 0 ? "" : locationOptions.value[idx] || "";
  medicineStore.fetchMedicines();
}

function handleResetFilters(): void {
  medicineStore.resetFilters();
  medicineStore.fetchMedicines();
}

function goAddMedicine(): void {
  uni.navigateTo({ url: "/pages/medicine-form/index?mode=create" });
}

function goDetail(med: MedicineListItem): void {
  uni.navigateTo({ url: `/pages/medicine-detail/index?id=${med.id}` });
}

function goRestock(): void {
  uni.reLaunch({ url: "/pages/restock/index" });
}

async function openPhotoModal(): Promise<void> {
  showPhotoModal.value = true;
  try {
    recognizeConfig.value = await getRecognizeConfigApi();
  } catch {
    // keep default mock badge if offline/error
  }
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
    showPhotoModal.value = false;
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

function handleScanEntry(): void {
  /* #ifdef H5 */
  barcodeInput.value = "";
  showBarcodeModal.value = true;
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
      showBarcodeModal.value = true;
    },
  });
  /* #endif */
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
    showBarcodeModal.value = false;
    uni.navigateTo({ url: "/pages/recognize-confirm/index" });
  } catch {
    // handled in request wrapper
  } finally {
    lookingUpBarcode.value = false;
  }
}
</script>

<template>
  <view v-if="ready" class="page-shell">
    <view class="top-header">
      <view class="header-left">
        <text class="family-name">
          {{ userStore.user?.family?.name || "家庭药箱" }}
        </text>
        <view class="user-meta-row">
          <text class="user-name">{{ userStore.user?.nickname }}</text>
          <text class="role-tag">
            {{ userStore.isAdmin ? "管理员" : "成员" }}
          </text>
        </view>
      </view>
      <button class="btn-primary add-btn" @click="goAddMedicine">
        + 手动录入
      </button>
    </view>

    <!-- 智能入库快捷入口 -->
    <view class="intake-bar">
      <view class="intake-btn intake-photo" @click="openPhotoModal">
        <text class="intake-title">拍照识药盒</text>
        <text class="intake-sub">AI 识别 + 标准库纠偏</text>
      </view>
      <view class="intake-btn intake-scan" @click="handleScanEntry">
        <text class="intake-title">扫码录入</text>
        <text class="intake-sub">69 码秒查与缓存沉淀</text>
      </view>
    </view>

    <!-- 四色状态看板 -->
    <view class="stats-grid">
      <view
        class="stat-card stat-total"
        :class="{ 'is-selected': medicineStore.statusFilter === '' }"
        @click="toggleStatusFilter('')"
      >
        <text class="stat-label">在库总数</text>
        <text class="stat-num">
          {{ medicineStore.dashboard?.total_medicines ?? 0 }}
        </text>
        <text class="stat-sub">
          共 {{ medicineStore.dashboard?.active_batches ?? 0 }} 个在库批次
        </text>
      </view>

      <view
        class="stat-card stat-warning"
        :class="{ 'is-selected': medicineStore.statusFilter === 'WARNING' }"
        @click="toggleStatusFilter('WARNING')"
      >
        <text class="stat-label">临期关注</text>
        <text class="stat-num">
          {{ medicineStore.dashboard?.warning_count ?? 0 }}
        </text>
        <text class="stat-sub">31~90 天到期批次</text>
      </view>

      <view
        class="stat-card stat-urgent"
        :class="{ 'is-selected': medicineStore.statusFilter === 'URGENT' }"
        @click="toggleStatusFilter('URGENT')"
      >
        <text class="stat-label">紧急预警</text>
        <text class="stat-num">
          {{ medicineStore.dashboard?.urgent_count ?? 0 }}
        </text>
        <text class="stat-sub">30 天内到期批次</text>
      </view>

      <view
        class="stat-card stat-expired"
        :class="{ 'is-selected': medicineStore.statusFilter === 'EXPIRED' }"
        @click="toggleStatusFilter('EXPIRED')"
      >
        <text class="stat-label">已过期批次</text>
        <text class="stat-num">
          {{ medicineStore.dashboard?.expired_count ?? 0 }}
        </text>
        <text class="stat-sub">点击筛选待清理</text>
      </view>
    </view>

    <!-- 低库存补货提示条 -->
    <view
      v-if="(medicineStore.dashboard?.low_stock_count ?? 0) > 0"
      class="restock-banner"
      @click="goRestock"
    >
      <text class="restock-banner-text">
        当前有 {{ medicineStore.dashboard?.low_stock_count }} 种药品低于预警库存，点击查看补货清单 →
      </text>
    </view>

    <!-- 搜索栏 -->
    <view class="search-bar">
      <input
        v-model="medicineStore.keyword"
        class="search-input"
        type="text"
        placeholder="搜索药名 / 69码 / 存放位置..."
        confirm-type="search"
        @input="handleKeywordInput"
        @confirm="medicineStore.fetchMedicines()"
      />
      <text
        v-if="medicineStore.keyword"
        class="search-clear"
        @click="clearKeyword"
      >
        清空
      </text>
      <button
        class="search-btn"
        @click="medicineStore.fetchMedicines()"
      >
        搜索
      </button>
    </view>

    <!-- 多维筛选栏 -->
    <view class="filter-section">
      <scroll-view class="chip-scroll" scroll-x>
        <view class="chip-row">
          <text
            class="filter-chip"
            :class="{ 'is-active': medicineStore.targetGroup === '' }"
            @click="selectTargetGroup('')"
          >
            全部人群
          </text>
          <text
            v-for="tg in TARGET_GROUPS"
            :key="tg"
            class="filter-chip"
            :class="{ 'is-active': medicineStore.targetGroup === tg }"
            @click="selectTargetGroup(tg)"
          >
            {{ tg }}
          </text>
        </view>
      </scroll-view>

      <view class="picker-row">
        <picker
          mode="selector"
          :range="categoryOptions"
          :value="categoryIndex"
          @change="onCategoryChange"
        >
          <view class="picker-pill">
            <text class="picker-text">
              分类：{{ medicineStore.category || "全部" }} ▾
            </text>
          </view>
        </picker>

        <picker
          mode="selector"
          :range="locationOptions"
          :value="locationIndex"
          @change="onLocationChange"
        >
          <view class="picker-pill">
            <text class="picker-text">
              位置：{{ medicineStore.location || "全部" }} ▾
            </text>
          </view>
        </picker>

        <text
          v-if="medicineStore.hasActiveFilters"
          class="reset-link"
          @click="handleResetFilters"
        >
          重置
        </text>
      </view>
    </view>

    <!-- 药品列表 -->
    <view v-if="medicineStore.loading && medicineStore.medicines.length === 0" class="loading-box">
      <text class="loading-text">正在加载药箱库存...</text>
    </view>

    <EmptyState
      v-else-if="medicineStore.medicines.length === 0"
      :title="medicineStore.hasActiveFilters ? '没有符合条件的药品' : '家庭药箱暂无药品'"
      :description="medicineStore.hasActiveFilters ? '可以尝试调整搜索关键词或筛选条件' : '点击下方按钮录入第一种常备药'"
      :action-text="medicineStore.hasActiveFilters ? '重置全部筛选' : '+ 录入第一种药品'"
      @action="medicineStore.hasActiveFilters ? handleResetFilters() : goAddMedicine()"
    />

    <view v-else class="med-list">
      <view
        v-for="med in medicineStore.medicines"
        :key="med.id"
        class="card med-card"
        @click="goDetail(med)"
      >
        <view class="med-top">
          <text class="med-name">{{ med.name }}</text>
          <StatusBadge :status="med.status" size="sm" />
        </view>

        <view class="med-tags">
          <text class="meta-tag">{{ med.category }}</text>
          <text class="meta-tag">{{ med.location }}</text>
          <text class="meta-tag">{{ med.target_group }}</text>
          <text v-if="med.is_low_stock" class="low-stock-tag">需补货</text>
        </view>

        <view class="med-bottom">
          <view class="qty-info">
            <text class="qty-label">可用余量：</text>
            <text class="qty-value">
              {{ formatQty(med.available_qty) }} {{ med.unit || "" }}
            </text>
            <text class="batch-count-text">（{{ med.batch_count }} 批）</text>
          </view>

          <view class="expiry-summary">
            <text
              v-if="med.nearest_expire_date"
              class="nearest-text"
              :class="{
                'text-urgent': med.status === 'URGENT' || med.status === 'EXPIRED',
                'text-warning': med.status === 'WARNING',
              }"
            >
              最近截止 {{ med.nearest_expire_date }} ·
              {{ formatRemainingText(med.nearest_remaining_days) }}
            </text>
            <text v-else class="nearest-text">暂无在库批次</text>
          </view>
        </view>

        <view v-if="med.expired_batch_count > 0" class="med-expired-tip">
          <text class="med-expired-tip-text">
            含 {{ med.expired_batch_count }} 个已过期批次待清理
          </text>
        </view>
      </view>
    </view>

    <BottomNav
      active="home"
      :restock-count="medicineStore.dashboard?.low_stock_count ?? 0"
    />

    <!-- 拍照识药盒弹窗 -->
    <view
      v-if="showPhotoModal"
      class="modal-mask"
      @click.self="!recognizing && (showPhotoModal = false)"
    >
      <view class="modal-card">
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
          <text class="progress-sub">
            将先核对 150 条本地标准药库，再跳转人工确认页
          </text>
        </view>

        <template v-else>
          <text class="modal-desc">
            上传药盒正面/侧面清晰照片，系统自动压缩（长边 ≤1280px）并结合标准库生成结构化表单。
          </text>

          <button class="btn-primary modal-full-btn" @click="choosePhotoAndRecognize">
            选择 / 拍摄药盒照片
          </button>

          <view v-if="recognizeConfig.mode === 'mock'" class="mock-demo-box">
            <text class="mock-demo-title">答辩演示模拟样本（Mock 模式）：</text>
            <button
              class="mock-sample-btn"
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
              class="mock-sample-btn"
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
              class="mock-sample-btn"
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

          <button class="btn-outline modal-close-btn" @click="showPhotoModal = false">
            关闭
          </button>
        </template>
      </view>
    </view>

    <!-- 69码扫码/调试弹窗 -->
    <view
      v-if="showBarcodeModal"
      class="modal-mask"
      @click.self="!lookingUpBarcode && (showBarcodeModal = false)"
    >
      <view class="modal-card">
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
            <text
              class="preset-chip"
              @click="barcodeInput = '6901234560028'"
            >
              6901234560028（家庭已有）
            </text>
            <text
              class="preset-chip"
              @click="barcodeInput = '6901234561015'"
            >
              6901234561015（999感冒灵）
            </text>
            <text
              class="preset-chip"
              @click="barcodeInput = '6999999999999'"
            >
              6999999999999（未命中）
            </text>
          </view>
        </view>

        <view class="modal-btn-row">
          <button
            class="btn-outline modal-half-btn"
            @click="showBarcodeModal = false"
          >
            取消
          </button>
          <button
            class="btn-primary modal-half-btn"
            :disabled="lookingUpBarcode"
            @click="submitBarcodeLookup()"
          >
            {{ lookingUpBarcode ? "查询中..." : "查询并核对入库" }}
          </button>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.top-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}

.header-left {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.family-name {
  font-size: 18px;
  font-weight: 700;
  color: var(--text-main);
}

.user-meta-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.user-name {
  font-size: 12px;
  color: var(--text-secondary);
}

.role-tag {
  font-size: 10px;
  font-weight: 600;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 1px 6px;
  border-radius: 6px;
}

.add-btn {
  height: 36px;
  line-height: 36px;
  font-size: 13px;
  padding: 0 14px;
  flex-shrink: 0;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
  margin-bottom: 10px;
}

.stat-card {
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 12px;
  padding: 11px 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  cursor: pointer;
}

.stat-card.is-selected {
  box-shadow: 0 0 0 2px currentColor;
}

.stat-total {
  color: var(--color-primary);
}

.stat-total .stat-num {
  color: var(--color-primary-dark);
}

.stat-warning {
  color: var(--status-warning);
  background-color: #FFFDF7;
}

.stat-urgent {
  color: var(--status-urgent);
  background-color: #FFF9F9;
}

.stat-expired {
  color: var(--status-expired);
  background-color: #FDF2F2;
  border-color: #ECC0C0;
}

.stat-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.stat-num {
  font-size: 22px;
  font-weight: 700;
  line-height: 1.25;
}

.stat-sub {
  font-size: 11px;
  color: var(--text-muted);
}

.restock-banner {
  background-color: #FEF7E6;
  border: 1px solid #F2CC8F;
  border-radius: 10px;
  padding: 9px 12px;
  margin-bottom: 10px;
  cursor: pointer;
}

.restock-banner-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-warning);
}

.search-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 10px;
  padding: 4px 6px 4px 12px;
  margin-bottom: 10px;
}

.search-input {
  flex: 1;
  height: 34px;
  font-size: 13px;
  color: var(--text-main);
}

.search-clear {
  font-size: 12px;
  color: var(--text-muted);
  padding: 0 4px;
}

.search-btn {
  margin: 0;
  height: 32px;
  line-height: 32px;
  padding: 0 12px;
  border-radius: 8px;
  background-color: var(--color-primary);
  color: #FFFFFF;
  font-size: 12px;
  font-weight: 600;
}

.filter-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}

.chip-scroll {
  width: 100%;
  white-space: nowrap;
}

.chip-row {
  display: inline-flex;
  gap: 8px;
}

.filter-chip {
  display: inline-block;
  padding: 5px 12px;
  border-radius: 999px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.filter-chip.is-active {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
  color: #FFFFFF;
}

.picker-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.picker-pill {
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 5px 10px;
}

.picker-text {
  font-size: 12px;
  color: var(--text-secondary);
  font-weight: 600;
}

.reset-link {
  font-size: 12px;
  color: var(--color-primary);
  font-weight: 600;
  margin-left: auto;
  padding: 4px 6px;
}

.loading-box {
  padding: 36px 0;
  text-align: center;
}

.loading-text {
  font-size: 13px;
  color: var(--text-muted);
}

.med-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.med-card {
  cursor: pointer;
}

.med-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.med-name {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
  flex: 1;
}

.med-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.meta-tag {
  font-size: 11px;
  color: var(--text-secondary);
  background-color: #EEF3F1;
  padding: 2px 8px;
  border-radius: 6px;
}

.low-stock-tag {
  font-size: 11px;
  font-weight: 700;
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
  padding: 2px 8px;
  border-radius: 6px;
}

.med-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.qty-info {
  display: flex;
  align-items: baseline;
}

.qty-label {
  font-size: 12px;
  color: var(--text-secondary);
}

.qty-value {
  font-size: 15px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.batch-count-text {
  font-size: 11px;
  color: var(--text-muted);
}

.nearest-text {
  font-size: 12px;
  color: var(--text-secondary);
}

.text-warning {
  color: var(--status-warning);
  font-weight: 600;
}

.text-urgent {
  color: var(--status-urgent);
  font-weight: 600;
}

.med-expired-tip {
  margin-top: 8px;
  padding-top: 7px;
  border-top: 1px solid #F3DCDC;
}

.med-expired-tip-text {
  font-size: 11px;
  font-weight: 600;
  color: var(--status-expired);
}

.intake-bar {
  display: flex;
  gap: 10px;
  margin-bottom: 12px;
}

.intake-btn {
  flex: 1;
  border-radius: 12px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  cursor: pointer;
}

.intake-photo {
  background-color: var(--color-primary);
  color: #FFFFFF;
}

.intake-scan {
  background-color: #FFFFFF;
  border: 1px solid var(--color-primary);
  color: var(--color-primary-dark);
}

.intake-title {
  font-size: 14px;
  font-weight: 700;
}

.intake-sub {
  font-size: 11px;
  opacity: 0.88;
}

.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 90;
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
