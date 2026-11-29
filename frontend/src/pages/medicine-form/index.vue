<script setup lang="ts">
import { computed, onUnmounted, reactive, ref } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";
import { addBatchApi } from "@/api/batch";
import { searchCatalogApi } from "@/api/catalog";
import { listLocationPhotosApi } from "@/api/family";
import {
  createMedicineApi,
  getMedicineDetailApi,
  updateMedicineApi,
  uploadMedicinePhotoApi,
} from "@/api/medicine";
import { resolveMediaUrl } from "@/api/request";
import type {
  CatalogCandidateOut,
  LocationPhotoOut,
  MedicineDetailOut,
  PhotoAnnotationItem,
  TargetGroup,
} from "@/api/types";
import MedicineAvatar from "@/components/MedicineAvatar.vue";
import MedicinePhotoAnnotator from "@/components/MedicinePhotoAnnotator.vue";
import OptionPickerModal, {
  type PickerOptionItem,
} from "@/components/OptionPickerModal.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import {
  LOCATION_HINT_EXAMPLES,
  OPEN_SHELF_PRESETS,
  PRESET_CATEGORIES,
  PRESET_UNITS,
  TARGET_GROUPS,
  addDaysIso,
  computePreviewEffectiveDate,
  formatQty,
  getTodayIso,
} from "@/utils/format";
import { compressImageToBase64 } from "@/utils/image";
import { getCategoryIcon } from "@/utils/safetyGuides";

const userStore = useUserStore();
const medicineStore = useMedicineStore();
const uiStore = useUiStore();

type FormMode = "create" | "edit" | "batch";

const mode = ref<FormMode>("create");
const medId = ref(0);
const ready = ref(false);
const loadedMed = ref<MedicineDetailOut | null>(null);
const prefilled = ref(false);
const submitting = ref(false);

const photoPreview = ref("");
const pendingPhotoBase64 = ref("");
const savedImageUrl = ref<string | null>(null);
const photoCleared = ref(false);
const photoAnnotations = ref<PhotoAnnotationItem[]>([]);
const showPhotoAnnotator = ref(false);

const locationPhotos = ref<LocationPhotoOut[]>([]);
const showCategoryPicker = ref(false);
const showLocationPicker = ref(false);
const showUnitPicker = ref(false);
const showMoreFields = ref(false);

const catalogSuggestions = ref<CatalogCandidateOut[]>([]);
const showCatalogDropdown = ref(false);
let searchTimer: ReturnType<typeof setTimeout> | null = null;

const medForm = reactive({
  name: "",
  category: "感冒解热",
  location: "",
  targetGroup: "成人通用" as TargetGroup,
  minStock: "1",
  barcode: "",
  approvalNumber: "",
});

const includeInitialBatch = ref(true);

const batchForm = reactive({
  qty: "1",
  unit: "盒",
  expireDate: addDaysIso(getTodayIso(), 180),
  isOpened: false,
  openedAt: getTodayIso(),
  openShelfDays: "28",
  note: "",
});

const previewEffectiveDate = computed(() => {
  if (!batchForm.isOpened) return batchForm.expireDate;
  return computePreviewEffectiveDate(
    batchForm.expireDate,
    batchForm.openedAt,
    Number(batchForm.openShelfDays),
  );
});

const submitButtonText = computed(() => {
  if (submitting.value) return "提交中...";
  if (mode.value === "edit") return "保存档案修改";
  if (mode.value === "batch") return "确认补录批次";
  return includeInitialBatch.value ? "保存档案并入库" : "仅保存药品档案";
});

const submitSummaryText = computed(() => {
  if (mode.value === "edit") {
    return `${medForm.location || "待填存放位置"} · 预警线 ${medForm.minStock || "1"}`;
  }
  if (mode.value === "batch") {
    return `补录 ${batchForm.qty || "1"} ${batchForm.unit || "盒"} · ${batchForm.expireDate}`;
  }
  if (!includeInitialBatch.value) {
    return `仅建档 · ${medForm.location || "待填存放位置"}`;
  }
  return `首批 ${batchForm.qty || "1"} ${batchForm.unit || "盒"} · 至 ${batchForm.expireDate}`;
});

const locationOptions = computed<string[]>(() => {
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const loc of [
    ...(medicineStore.dashboard?.locations || []),
    ...locationPhotos.value.map((p) => p.location_name),
    medForm.location,
  ]) {
    const clean = (loc || "").trim();
    if (clean && !seen.has(clean)) {
      seen.add(clean);
      ordered.push(clean);
    }
  }
  return ordered;
});

function hasPhotoForLocation(loc: string): boolean {
  return locationPhotos.value.some((p) => p.location_name === loc);
}

const categoryPickerOptions = computed<PickerOptionItem[]>(() =>
  PRESET_CATEGORIES.map((cat) => ({
    value: cat,
    label: cat,
    icon: getCategoryIcon(cat),
  })),
);

const locationPickerOptions = computed<PickerOptionItem[]>(() =>
  locationOptions.value.map((loc) => ({
    value: loc,
    label: loc,
    badge: hasPhotoForLocation(loc) ? "实景图" : undefined,
  })),
);

const unitPickerOptions = computed<PickerOptionItem[]>(() =>
  PRESET_UNITS.map((u) => ({
    value: u,
    label: u,
  })),
);

const filledMoreFieldsCount = computed(() => {
  let count = 0;
  if (mode.value !== "batch" && medForm.barcode.trim()) count += 1;
  if (mode.value !== "batch" && medForm.approvalNumber.trim()) count += 1;
  if (
    (mode.value === "batch" || (mode.value === "create" && includeInitialBatch.value)) &&
    batchForm.note.trim()
  ) {
    count += 1;
  }
  return count;
});

const moreFieldsSummary = computed(() => {
  const parts: string[] = [];
  if (mode.value !== "batch" && medForm.barcode.trim()) {
    parts.push(`条码 ${medForm.barcode.trim()}`);
  }
  if (mode.value !== "batch" && medForm.approvalNumber.trim()) {
    parts.push(medForm.approvalNumber.trim());
  }
  if (
    (mode.value === "batch" || (mode.value === "create" && includeInitialBatch.value)) &&
    batchForm.note.trim()
  ) {
    parts.push("含备注");
  }
  return parts.join(" · ");
});

onLoad((options) => {
  const rawMode = String(options?.mode || "create");
  mode.value =
    rawMode === "edit" || rawMode === "batch" ? rawMode : "create";
  medId.value = Number(options?.medId || 0);

  const titleMap: Record<FormMode, string> = {
    create: "录入药品",
    edit: "编辑药品档案",
    batch: "补录新批次",
  };
  uni.setNavigationBarTitle({ title: titleMap[mode.value] });
});

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  ready.value = true;
  if (!medicineStore.dashboard) {
    medicineStore.fetchDashboard().catch(() => undefined);
  }
  listLocationPhotosApi()
    .then((list) => {
      locationPhotos.value = list;
    })
    .catch(() => undefined);

  if (
    (mode.value === "edit" || mode.value === "batch") &&
    medId.value > 0 &&
    !prefilled.value
  ) {
    prefilled.value = true;
    try {
      const detail = await getMedicineDetailApi(medId.value);
      loadedMed.value = detail;
      if (mode.value === "edit") {
        medForm.name = detail.name;
        medForm.category = detail.category;
        medForm.location = detail.location;
        medForm.targetGroup = detail.target_group;
        medForm.minStock = String(detail.min_stock);
        medForm.barcode = detail.barcode || "";
        medForm.approvalNumber = detail.approval_number || "";
        savedImageUrl.value = detail.image_url || null;
        photoPreview.value = resolveMediaUrl(detail.image_url);
        photoAnnotations.value = (detail.photo_annotations || []).map((p) => ({
          ...p,
        }));
        pendingPhotoBase64.value = "";
        photoCleared.value = false;
      } else if (mode.value === "batch" && detail.unit) {
        batchForm.unit = detail.unit;
      }
    } catch {
      // handled by request wrapper
    }
  }
});

onUnmounted(() => {
  if (searchTimer) {
    clearTimeout(searchTimer);
    searchTimer = null;
  }
});

function handleNameInput(): void {
  if (mode.value !== "create") return;
  const kw = medForm.name.trim();
  if (searchTimer) clearTimeout(searchTimer);
  if (kw.length < 2) {
    catalogSuggestions.value = [];
    showCatalogDropdown.value = false;
    return;
  }
  searchTimer = setTimeout(async () => {
    try {
      const list = await searchCatalogApi(kw, 5);
      catalogSuggestions.value = list;
      showCatalogDropdown.value = list.length > 0;
    } catch {
      catalogSuggestions.value = [];
      showCatalogDropdown.value = false;
    }
  }, 260);
}

function applyCatalogSuggestion(item: CatalogCandidateOut): void {
  medForm.name = item.name;
  medForm.category = item.category;
  medForm.targetGroup = item.target_group;
  if (item.barcode) medForm.barcode = item.barcode;
  if (item.approval_number) medForm.approvalNumber = item.approval_number;
  if (item.default_unit) batchForm.unit = item.default_unit;
  if (item.default_open_shelf_days) {
    batchForm.openShelfDays = String(item.default_open_shelf_days);
  }
  showCatalogDropdown.value = false;
  uni.showToast({ title: `已按「${item.name}」自动填充档案`, icon: "none" });
}

function adjustMinStock(delta: number): void {
  const cur = Math.floor(Number(medForm.minStock) || 0);
  medForm.minStock = String(Math.max(0, cur + delta));
}

function adjustBatchQty(delta: number): void {
  const cur = Number(batchForm.qty) || 0;
  const next = Math.max(0.5, Math.round((cur + delta) * 100) / 100);
  batchForm.qty = formatQty(next);
}

function applyQuickExpiry(months: number): void {
  const now = new Date();
  const targetMonth = now.getMonth() + months;
  const day = now.getDate();
  const base = new Date(now.getFullYear(), targetMonth, 1);
  const lastDay = new Date(base.getFullYear(), base.getMonth() + 1, 0).getDate();
  base.setDate(Math.min(day, lastDay));
  const y = base.getFullYear();
  const m = String(base.getMonth() + 1).padStart(2, "0");
  const d = String(base.getDate()).padStart(2, "0");
  batchForm.expireDate = `${y}-${m}-${d}`;
}

function onExpireDateChange(e: { detail: { value: string } }): void {
  batchForm.expireDate = e.detail.value;
}

function onOpenedDateChange(e: { detail: { value: string } }): void {
  batchForm.openedAt = e.detail.value;
}

function toggleOpened(): void {
  batchForm.isOpened = !batchForm.isOpened;
}

function chooseMedicinePhoto(): void {
  uni.chooseImage({
    count: 1,
    sizeType: ["compressed", "original"],
    sourceType: ["album", "camera"],
    success: async (res) => {
      const rawPaths = Array.isArray(res.tempFilePaths)
        ? res.tempFilePaths
        : res.tempFilePaths
          ? [res.tempFilePaths]
          : [];
      const path = rawPaths[0];
      if (!path) return;
      try {
        const compressed = await compressImageToBase64(path, 800, 0.78);
        pendingPhotoBase64.value = compressed;
        photoPreview.value = compressed;
        photoCleared.value = false;
      } catch (err) {
        uni.showToast({
          title: err instanceof Error ? err.message : "图片处理失败",
          icon: "none",
        });
      }
    },
  });
}

function clearMedicinePhoto(): void {
  photoPreview.value = "";
  pendingPhotoBase64.value = "";
  savedImageUrl.value = null;
  photoAnnotations.value = [];
  photoCleared.value = true;
  showPhotoAnnotator.value = false;
}

function validateBatchFields(): boolean {
  const qty = Number(batchForm.qty);
  if (!Number.isFinite(qty) || qty <= 0) {
    uni.showToast({ title: "入库数量必须大于 0", icon: "none" });
    return false;
  }
  if (!batchForm.unit.trim()) {
    uni.showToast({ title: "请填写库存单位", icon: "none" });
    return false;
  }
  if (!batchForm.expireDate) {
    uni.showToast({ title: "请选择包装有效期", icon: "none" });
    return false;
  }
  if (batchForm.isOpened) {
    const days = Math.floor(Number(batchForm.openShelfDays));
    if (!Number.isFinite(days) || days <= 0) {
      uni.showToast({ title: "开封后有效天数必须大于 0", icon: "none" });
      return false;
    }
  }
  return true;
}

function buildBatchPayload() {
  return {
    qty: Number(batchForm.qty),
    unit: batchForm.unit.trim(),
    expire_date: batchForm.expireDate,
    opened_at: batchForm.isOpened ? batchForm.openedAt : null,
    open_shelf_days: batchForm.isOpened
      ? Math.floor(Number(batchForm.openShelfDays))
      : null,
    note: batchForm.note.trim() || null,
  };
}

async function handleSubmit(): Promise<void> {
  if (mode.value === "batch") {
    if (!validateBatchFields()) return;
    submitting.value = true;
    try {
      await addBatchApi(medId.value, buildBatchPayload());
      uni.showToast({ title: "批次补录成功", icon: "success" });
      setTimeout(() => {
        uni.navigateBack({
          fail: () => {
            uni.redirectTo({
              url: `/pages/medicine-detail/index?id=${medId.value}`,
            });
          },
        });
      }, 200);
    } catch {
      // handled in request wrapper
    } finally {
      submitting.value = false;
    }
    return;
  }

  if (!medForm.name.trim()) {
    uni.showToast({ title: "请填写药品名称", icon: "none" });
    return;
  }
  if (!medForm.category.trim()) {
    uni.showToast({ title: "请选择症状分类", icon: "none" });
    return;
  }
  if (!medForm.location.trim()) {
    uni.showToast({ title: "请填写或选择存放位置", icon: "none" });
    showLocationPicker.value = true;
    return;
  }
  const minStock = Math.floor(Number(medForm.minStock));
  if (!Number.isFinite(minStock) || minStock < 0) {
    uni.showToast({ title: "低库存阈值必须为非负整数", icon: "none" });
    return;
  }

  if (mode.value === "create" && includeInitialBatch.value && !validateBatchFields()) {
    return;
  }

  submitting.value = true;
  try {
    let finalImageUrl = savedImageUrl.value;
    if (pendingPhotoBase64.value) {
      const upRes = await uploadMedicinePhotoApi(pendingPhotoBase64.value);
      finalImageUrl = upRes.image_url;
    } else if (photoCleared.value) {
      finalImageUrl = null;
    }
    const finalAnnotations = finalImageUrl ? photoAnnotations.value : [];

    if (mode.value === "edit") {
      await updateMedicineApi(medId.value, {
        name: medForm.name.trim(),
        category: medForm.category.trim(),
        location: medForm.location.trim(),
        target_group: medForm.targetGroup,
        min_stock: minStock,
        barcode: medForm.barcode.trim() || null,
        approval_number: medForm.approvalNumber.trim() || null,
        image_url: finalImageUrl,
        photo_annotations: finalAnnotations,
      });
      uni.showToast({ title: "档案已更新", icon: "success" });
      setTimeout(() => {
        uni.navigateBack({
          fail: () => {
            uni.redirectTo({
              url: `/pages/medicine-detail/index?id=${medId.value}`,
            });
          },
        });
      }, 200);
    } else {
      const created = await createMedicineApi({
        name: medForm.name.trim(),
        category: medForm.category.trim(),
        location: medForm.location.trim(),
        target_group: medForm.targetGroup,
        min_stock: minStock,
        barcode: medForm.barcode.trim() || null,
        approval_number: medForm.approvalNumber.trim() || null,
        image_url: finalImageUrl,
        photo_annotations: finalAnnotations,
        initial_batch: includeInitialBatch.value ? buildBatchPayload() : null,
      });
      uni.showToast({ title: "药品录入成功", icon: "success" });
      setTimeout(() => {
        uni.redirectTo({
          url: `/pages/medicine-detail/index?id=${created.id}`,
        });
      }, 200);
    }
  } catch {
    // handled in request wrapper
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <view
    v-if="ready"
    class="form-page"
    :class="{ 'is-care-mode': uiStore.careMode }"
  >
    <!-- 补录批次顶部目标药品卡 -->
    <view v-if="mode === 'batch' && loadedMed" class="card target-med-card xs-fade-up">
      <MedicineAvatar
        :image-url="loadedMed.image_url"
        :category="loadedMed.category"
        :pin-count="loadedMed.photo_annotations?.length || 0"
        size="md"
      />
      <view class="target-info">
        <text class="target-label">正在为以下药品补录新批号</text>
        <text class="target-name">{{ loadedMed.name }}</text>
        <text class="target-meta">
          {{ loadedMed.category }} · 📍 {{ loadedMed.location }} · 可用 {{ formatQty(loadedMed.available_qty) }} {{ loadedMed.unit || "" }}
        </text>
      </view>
    </view>

    <!-- 实时档案封面预览卡（录入 / 编辑共用） -->
    <view
      v-if="mode !== 'batch'"
      class="card preview-hero-card xs-fade-up"
      data-testid="form-preview-card"
    >
      <view class="preview-top-row">
        <MedicineAvatar
          :image-url="photoPreview || null"
          :category="medForm.category"
          :pin-count="photoAnnotations.length"
          size="md"
        />
        <view class="preview-info">
          <text class="preview-name">
            {{ medForm.name.trim() || "未命名药品" }}
          </text>
          <view class="preview-tags">
            <text class="preview-tag">{{ medForm.category }}</text>
            <text
              class="preview-tag"
              :class="{ 'preview-tag-empty': !medForm.location.trim() }"
            >
              📍 {{ medForm.location.trim() || "待填存放位置" }}
            </text>
            <text class="preview-tag">{{ medForm.targetGroup }}</text>
          </view>
        </view>
        <view
          class="photo-compact-btn xs-pressable"
          data-testid="form-photo-btn"
          @click="chooseMedicinePhoto"
        >
          <text class="photo-compact-text">
            {{ photoPreview ? "更换照" : "📷 拍实物" }}
          </text>
        </view>
      </view>

      <!-- 已有实物照时提供可折叠图钉打标栏，告别半屏编辑器堵门 -->
      <view v-if="photoPreview" class="photo-pin-bar">
        <view
          class="photo-pin-toggle"
          data-testid="toggle-photo-annotator"
          @click="showPhotoAnnotator = !showPhotoAnnotator"
        >
          <text class="photo-pin-title">
            📌 药盒图上标记（已标 {{ photoAnnotations.length }} 处）
          </text>
          <text class="photo-pin-link">
            {{ showPhotoAnnotator ? "收起标注 ▴" : "展开标注 ▾" }}
          </text>
        </view>
        <text class="photo-remove-link" @click="clearMedicinePhoto">移除</text>
      </view>

      <view v-if="photoPreview && showPhotoAnnotator" class="annotator-drawer">
        <MedicinePhotoAnnotator
          :image-url="photoPreview"
          :annotations="photoAnnotations"
          :editable="true"
          :show-zoom="false"
          @update:annotations="photoAnnotations = $event"
        />
      </view>
    </view>

    <!-- 药品核心档案 -->
    <view v-if="mode !== 'batch'" class="card form-card xs-fade-up">
      <text class="section-title">药品核心档案</text>

      <view class="field-group">
        <text class="field-label">药品名称 *</text>
        <input
          v-model="medForm.name"
          class="field-input"
          type="text"
          data-testid="med-name-input"
          placeholder="输入药名（新建时自动联想 1020 种常备药快填）"
          @input="handleNameInput"
        />
        <!-- 1020 种标准药库快填联想 -->
        <view
          v-if="mode === 'create' && showCatalogDropdown && catalogSuggestions.length > 0"
          class="catalog-suggest-box"
          data-testid="catalog-suggest-list"
        >
          <view class="catalog-suggest-head">
            <text class="catalog-suggest-tip">标准药库一键快填</text>
            <text class="catalog-suggest-close" @click="showCatalogDropdown = false">
              收起
            </text>
          </view>
          <view
            v-for="item in catalogSuggestions"
            :key="item.id"
            class="catalog-suggest-item xs-pressable"
            :data-testid="`catalog-suggest-${item.id}`"
            @click="applyCatalogSuggestion(item)"
          >
            <view class="suggest-main">
              <text class="suggest-name">{{ item.name }}</text>
              <text class="suggest-meta">
                {{ item.category }} · {{ item.target_group }} · {{ item.default_unit }}
              </text>
            </view>
            <text class="suggest-apply">套用 ›</text>
          </view>
        </view>
      </view>

      <!-- 单行弹窗选择器：症状分类 -->
      <view
        class="picker-row-card xs-pressable"
        data-testid="open-category-picker"
        @click="showCategoryPicker = true"
      >
        <view class="picker-row-left">
          <text class="picker-row-label">症状分类 *</text>
          <view class="picker-val-wrap">
            <image
              :src="getCategoryIcon(medForm.category)"
              mode="aspectFit"
              class="picker-cat-icon"
            />
            <text class="picker-row-val">{{ medForm.category }}</text>
          </view>
        </view>
        <text class="picker-row-arrow">选择 ›</text>
      </view>

      <!-- 单行弹窗选择器：药箱存放位置 -->
      <view
        class="picker-row-card xs-pressable"
        data-testid="open-location-picker"
        @click="showLocationPicker = true"
      >
        <view class="picker-row-left">
          <text class="picker-row-label">药箱存放位置 *</text>
          <view class="picker-val-wrap">
            <text
              v-if="medForm.location.trim()"
              class="picker-row-val"
            >
              📍 {{ medForm.location }}
            </text>
            <text v-else class="picker-row-placeholder">
              请添加或选择存放位置
            </text>
            <text
              v-if="medForm.location.trim() && hasPhotoForLocation(medForm.location)"
              class="loc-photo-pill"
            >
              实景图
            </text>
          </view>
        </view>
        <text class="picker-row-arrow">
          {{ locationOptions.length > 0 ? "选择 ›" : "去添加 ›" }}
        </text>
      </view>

      <!-- 三段式适用人群控件 -->
      <view class="field-group">
        <text class="field-label">适用人群 *</text>
        <view class="seg-track">
          <view
            v-for="tg in TARGET_GROUPS"
            :key="tg"
            class="seg-item"
            :class="{ 'is-active': medForm.targetGroup === tg }"
            :data-testid="`tg-seg-${tg}`"
            @click="medForm.targetGroup = tg"
          >
            <text class="seg-text">{{ tg }}</text>
          </view>
        </view>
      </view>

      <!-- 低库存提醒线步进器 -->
      <view class="stepper-bar">
        <view class="stepper-label-col">
          <text class="field-label" style="margin-bottom: 0">低库存补货提醒线</text>
          <text class="stepper-sub">可用余量 ≤ 此数值时自动提醒补货</text>
        </view>
        <view class="stepper-ctrl">
          <view
            class="step-btn"
            data-testid="min-stock-dec"
            @click="adjustMinStock(-1)"
          >
            <text class="step-btn-text">-</text>
          </view>
          <input
            v-model="medForm.minStock"
            class="step-input"
            type="number"
          />
          <view
            class="step-btn"
            data-testid="min-stock-inc"
            @click="adjustMinStock(1)"
          >
            <text class="step-btn-text">+</text>
          </view>
        </view>
      </view>
    </view>

    <!-- 首批/新批号库存信息 -->
    <view v-if="mode === 'create' || mode === 'batch'" class="card form-card xs-fade-up">
      <view class="batch-header">
        <text class="section-title">
          {{ mode === "batch" ? "新批号库存信息" : "首批库存入库" }}
        </text>
        <view
          v-if="mode === 'create'"
          class="batch-toggle-pill xs-pressable"
          :class="{ 'is-on': includeInitialBatch }"
          @click="includeInitialBatch = !includeInitialBatch"
        >
          <text class="batch-toggle-text">
            {{ includeInitialBatch ? "已启用入库" : "仅建档不入库" }}
          </text>
        </view>
      </view>

      <template v-if="mode === 'batch' || includeInitialBatch">
        <!-- 数量步进器 + 单位选择 -->
        <view class="qty-unit-row">
          <view class="qty-col">
            <text class="field-label">入库数量 *</text>
            <view class="stepper-ctrl is-full">
              <view
                class="step-btn"
                data-testid="batch-qty-dec"
                @click="adjustBatchQty(-1)"
              >
                <text class="step-btn-text">-</text>
              </view>
              <input
                v-model="batchForm.qty"
                class="step-input flex-input"
                type="digit"
              />
              <view
                class="step-btn"
                data-testid="batch-qty-inc"
                @click="adjustBatchQty(1)"
              >
                <text class="step-btn-text">+</text>
              </view>
            </view>
          </view>

          <view class="unit-col">
            <text class="field-label">单位 *</text>
            <view
              class="unit-trigger xs-pressable"
              data-testid="open-unit-picker"
              @click="showUnitPicker = true"
            >
              <text class="unit-trigger-val">{{ batchForm.unit || "盒" }}</text>
              <text class="unit-trigger-arrow">▾</text>
            </view>
          </view>
        </view>

        <!-- 包装有效期 + 快捷效期 -->
        <view class="field-group">
          <text class="field-label">包装有效期至 *</text>
          <picker
            mode="date"
            :value="batchForm.expireDate"
            @change="onExpireDateChange"
          >
            <view class="picker-box">
              <text class="picker-val">{{ batchForm.expireDate }}</text>
              <text class="picker-hint">日历选择 ›</text>
            </view>
          </picker>
          <view class="quick-date-row">
            <text
              class="quick-date-btn xs-pressable"
              data-testid="quick-exp-6m"
              @click="applyQuickExpiry(6)"
            >
              +6 个月
            </text>
            <text
              class="quick-date-btn xs-pressable"
              data-testid="quick-exp-1y"
              @click="applyQuickExpiry(12)"
            >
              +1 年
            </text>
            <text
              class="quick-date-btn xs-pressable"
              data-testid="quick-exp-2y"
              @click="applyQuickExpiry(24)"
            >
              +2 年
            </text>
          </view>
        </view>

        <!-- 现代滑动开关：是否已开封 -->
        <view class="opened-toggle-row" @click="toggleOpened">
          <view class="toggle-text-col">
            <text class="toggle-title">是否已开封使用</text>
            <text class="toggle-sub">滴眼液/糖浆等开封后有效天数会缩短</text>
          </view>
          <view class="switch-track" :class="{ 'is-on': batchForm.isOpened }">
            <view class="switch-thumb" />
          </view>
        </view>

        <view v-if="batchForm.isOpened" class="opened-panel">
          <view class="field-group">
            <text class="field-label">首次开封日期</text>
            <picker
              mode="date"
              :value="batchForm.openedAt"
              @change="onOpenedDateChange"
            >
              <view class="picker-box is-white">
                <text class="picker-val">{{ batchForm.openedAt }}</text>
                <text class="picker-hint">选择日期 ›</text>
              </view>
            </picker>
          </view>

          <view class="field-group">
            <text class="field-label">开封后有效天数</text>
            <input
              v-model="batchForm.openShelfDays"
              class="field-input is-white"
              type="number"
              placeholder="如：28"
            />
            <view class="chip-grid">
              <text
                v-for="preset in OPEN_SHELF_PRESETS"
                :key="preset.label"
                class="select-chip"
                :class="{ 'is-active': Number(batchForm.openShelfDays) === preset.days }"
                @click="batchForm.openShelfDays = String(preset.days)"
              >
                {{ preset.label }}
              </text>
            </view>
          </view>

          <text class="preview-line">
            折算后有效截止日：{{ previewEffectiveDate }}
          </text>
        </view>
      </template>
    </view>

    <!-- 低频选填字段折叠抽屉 -->
    <view class="card form-card more-card xs-fade-up">
      <view
        class="more-head"
        data-testid="toggle-more-fields"
        @click="showMoreFields = !showMoreFields"
      >
        <view class="more-head-left">
          <text class="section-title" style="margin-bottom: 0">
            更多专业信息（选填）
          </text>
          <text v-if="filledMoreFieldsCount > 0" class="more-count-badge">
            已填 {{ filledMoreFieldsCount }} 项
          </text>
        </view>
        <text class="more-toggle-link">
          {{ showMoreFields ? "收起 ▴" : "展开 ▾" }}
        </text>
      </view>

      <text
        v-if="!showMoreFields"
        class="more-summary-hint"
        @click="showMoreFields = true"
      >
        {{
          moreFieldsSummary ||
          (mode === "batch"
            ? "可补充入库原因或备注说明"
            : "含 69 条形码、国药准字与入库备注（点击展开补充）")
        }}
      </text>

      <view v-if="showMoreFields" class="more-body">
        <template v-if="mode !== 'batch'">
          <view class="field-group">
            <text class="field-label">69 条形码</text>
            <input
              v-model="medForm.barcode"
              class="field-input"
              type="text"
              placeholder="例如：6901234567890"
            />
          </view>

          <view class="field-group">
            <text class="field-label">国药准字</text>
            <input
              v-model="medForm.approvalNumber"
              class="field-input"
              type="text"
              placeholder="例如：国药准字H10900089"
            />
          </view>
        </template>

        <view
          v-if="mode === 'batch' || (mode === 'create' && includeInitialBatch)"
          class="field-group"
        >
          <text class="field-label">入库备注</text>
          <input
            v-model="batchForm.note"
            class="field-input"
            type="text"
            placeholder="如：药店新购入、备用补充"
          />
        </view>
      </view>
    </view>

    <!-- 吸底固定保存栏 -->
    <view class="sticky-submit-bar">
      <text class="sticky-summary">{{ submitSummaryText }}</text>
      <button
        class="btn-primary sticky-submit-btn xs-pressable"
        :disabled="submitting"
        data-testid="form-submit-btn"
        @click="handleSubmit"
      >
        {{ submitButtonText }}
      </button>
    </view>

    <!-- 通用选择弹窗：症状分类 / 存放位置 / 库存单位 -->
    <OptionPickerModal
      v-model:visible="showCategoryPicker"
      v-model="medForm.category"
      title="选择症状分类"
      subtitle="选规范居家分类，或在下方自定义（自定义自动使用「其他」图标）"
      layout="grid"
      :options="categoryPickerOptions"
      custom-placeholder="输入自定义症状分类（自动配「其他」图标）"
    />

    <OptionPickerModal
      v-model:visible="showLocationPicker"
      v-model="medForm.location"
      title="选择或添加存放位置"
      :subtitle="locationPickerOptions.length > 0 ? '选择本家庭已有分区，或在下方新建位置' : '首次录入，请手动添加家里的第一个存放位置'"
      layout="list"
      :options="locationPickerOptions"
      empty-text="当前家庭药箱还没有存放位置，请在下方手动输入添加"
      custom-placeholder="输入存放位置名称（如：主卧床头抽屉）"
      :custom-hint-text="`参考写法：${LOCATION_HINT_EXAMPLES.join('、')}`"
      custom-button-text="确定"
    />

    <OptionPickerModal
      v-model:visible="showUnitPicker"
      v-model="batchForm.unit"
      title="选择库存单位"
      layout="grid"
      :options="unitPickerOptions"
      custom-placeholder="输入自定义单位（如：支、贴）"
    />
  </view>
</template>

<style scoped>
.form-page {
  min-height: 100vh;
  background-color: var(--bg-page);
  padding: 14px 14px 92px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.target-med-card {
  display: flex;
  align-items: center;
  gap: 12px;
  background-color: var(--color-primary-soft);
  border-color: #B4DDD8;
}

.target-info {
  flex: 1;
  min-width: 0;
}

.target-label {
  display: block;
  font-size: 11px;
  color: var(--color-primary-dark);
}

.target-name {
  display: block;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-main);
  margin: 2px 0;
}

.target-meta {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
}

.preview-hero-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  border-color: #C9E2DA;
  background: linear-gradient(180deg, #FFFFFF 0%, #F7FBFA 100%);
}

.preview-top-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.preview-info {
  flex: 1;
  min-width: 0;
}

.preview-name {
  display: block;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.preview-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 4px;
}

.preview-tag {
  font-size: 10px;
  font-weight: 600;
  color: var(--text-secondary);
  background-color: #EAF2EF;
  padding: 2px 7px;
  border-radius: 6px;
}

.preview-tag-empty {
  color: #8A9A94;
  background-color: #F2F5F4;
}

.photo-compact-btn {
  padding: 6px 10px;
  border-radius: 9px;
  background-color: var(--color-primary-soft);
  border: 1px solid #B7DCD4;
  flex-shrink: 0;
  cursor: pointer;
}

.photo-compact-text {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.photo-pin-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 8px;
  border-top: 1px solid #E5F0EC;
}

.photo-pin-toggle {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
}

.photo-pin-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-main);
}

.photo-pin-link {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
}

.photo-remove-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-urgent);
  flex-shrink: 0;
  cursor: pointer;
}

.annotator-drawer {
  padding-top: 4px;
}

.form-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.section-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.batch-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.batch-toggle-pill {
  padding: 4px 10px;
  border-radius: 999px;
  background-color: #EEF3F1;
  border: 1px solid #D4E0DC;
  cursor: pointer;
}

.batch-toggle-pill.is-on {
  background-color: var(--color-primary-soft);
  border-color: #A9D6CF;
}

.batch-toggle-text {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.field-input {
  width: 100%;
  height: 40px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 9px;
  padding: 0 12px;
  font-size: 14px;
  color: var(--text-main);
  box-sizing: border-box;
}

.field-input.is-white,
.picker-box.is-white {
  background-color: #FFFFFF;
}

.catalog-suggest-box {
  border: 1px solid #B7DCD4;
  border-radius: 10px;
  background-color: #F5FBF9;
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.catalog-suggest-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.catalog-suggest-tip {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.catalog-suggest-close {
  font-size: 11px;
  color: var(--text-muted);
  cursor: pointer;
}

.catalog-suggest-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background-color: #FFFFFF;
  border: 1px solid #DCEAE5;
  border-radius: 8px;
  padding: 8px 10px;
  cursor: pointer;
}

.suggest-main {
  flex: 1;
  min-width: 0;
}

.suggest-name {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.suggest-meta {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 1px;
}

.suggest-apply {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.picker-row-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background-color: #F7FAF9;
  border: 1px solid #DCE7E3;
  cursor: pointer;
}

.picker-row-left {
  flex: 1;
  min-width: 0;
}

.picker-row-label {
  display: block;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  margin-bottom: 3px;
}

.picker-val-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
}

.picker-cat-icon {
  width: 18px;
  height: 18px;
  flex-shrink: 0;
}

.picker-row-val {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.picker-row-placeholder {
  font-size: 13px;
  font-weight: 600;
  color: #8A9A94;
}

.loc-photo-pill {
  font-size: 10px;
  font-weight: 700;
  color: #0F766E;
  background-color: #DDF3EE;
  padding: 1px 6px;
  border-radius: 999px;
}

.picker-row-arrow {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.seg-track {
  display: flex;
  background-color: #E8F0ED;
  border-radius: 10px;
  padding: 3px;
  gap: 3px;
}

.seg-item {
  flex: 1;
  height: 34px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  cursor: pointer;
}

.seg-item.is-active {
  background-color: #FFFFFF;
  box-shadow: 0 1px 4px rgba(17, 24, 22, 0.08);
}

.seg-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.seg-item.is-active .seg-text {
  font-weight: 700;
  color: var(--color-primary-dark);
}

.stepper-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 4px;
}

.stepper-label-col {
  flex: 1;
  min-width: 0;
}

.stepper-sub {
  display: block;
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}

.stepper-ctrl {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.stepper-ctrl.is-full {
  width: 100%;
}

.step-btn {
  width: 34px;
  height: 36px;
  border-radius: 8px;
  border: 1px solid #C8DDD7;
  background-color: #F4F9F7;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
}

.step-btn-text {
  font-size: 17px;
  font-weight: 700;
  color: var(--color-primary-dark);
  line-height: 1;
}

.step-input {
  width: 52px;
  height: 36px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  text-align: center;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.step-input.flex-input {
  flex: 1;
  min-width: 0;
}

.qty-unit-row {
  display: flex;
  gap: 10px;
  align-items: flex-end;
}

.qty-col {
  flex: 1.4;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.unit-col {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.unit-trigger {
  height: 36px;
  background-color: #F7FAF9;
  border: 1px solid #DCE7E3;
  border-radius: 8px;
  padding: 0 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  cursor: pointer;
}

.unit-trigger-val {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.unit-trigger-arrow {
  font-size: 12px;
  color: var(--color-primary);
}

.picker-box {
  height: 40px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 9px;
  padding: 0 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.picker-val {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-main);
}

.picker-hint {
  font-size: 12px;
  color: var(--color-primary);
}

.quick-date-row {
  display: flex;
  gap: 8px;
  margin-top: 2px;
}

.quick-date-btn {
  flex: 1;
  text-align: center;
  padding: 6px 0;
  border-radius: 8px;
  background-color: #EDF8F5;
  border: 1px solid #CBE5DD;
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
  cursor: pointer;
}

.opened-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background-color: #F6F8F7;
  border: 1px solid var(--border-line);
  cursor: pointer;
}

.toggle-text-col {
  flex: 1;
  min-width: 0;
}

.toggle-title {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.toggle-sub {
  display: block;
  font-size: 11px;
  color: var(--text-muted);
}

.switch-track {
  width: 44px;
  height: 24px;
  border-radius: 999px;
  background-color: #CBD7D2;
  padding: 2px;
  display: flex;
  align-items: center;
  transition: background-color 0.2s ease;
  box-sizing: border-box;
  flex-shrink: 0;
}

.switch-track.is-on {
  background-color: var(--color-primary);
  justify-content: flex-end;
}

.switch-thumb {
  width: 20px;
  height: 20px;
  border-radius: 999px;
  background-color: #FFFFFF;
  box-shadow: 0 1px 3px rgba(17, 24, 22, 0.22);
}

.opened-panel {
  background-color: #FFFDF7;
  border: 1px solid #F3D19E;
  border-radius: 10px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.chip-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 2px;
}

.select-chip {
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 999px;
  background-color: #EEF3F1;
  color: var(--text-secondary);
  font-weight: 600;
}

.select-chip.is-active {
  background-color: var(--color-primary);
  color: #FFFFFF;
}

.preview-line {
  font-size: 13px;
  font-weight: 700;
  color: var(--status-warning);
}

.more-card {
  gap: 8px;
}

.more-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
}

.more-head-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.more-count-badge {
  font-size: 10px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 7px;
  border-radius: 999px;
}

.more-toggle-link {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
}

.more-summary-hint {
  font-size: 12px;
  color: var(--text-muted);
  cursor: pointer;
}

.more-body {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-top: 6px;
  border-top: 1px solid #E9F0ED;
}

.sticky-submit-bar {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 60;
  background-color: #FFFFFF;
  border-top: 1px solid var(--border-line);
  padding: 10px 14px calc(10px + env(safe-area-inset-bottom));
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  box-shadow: 0 -4px 16px rgba(17, 24, 22, 0.08);
}

/* #ifdef H5 */
.sticky-submit-bar {
  left: 50%;
  right: auto;
  transform: translateX(-50%);
  width: 100%;
  max-width: var(--app-max-width, 100%);
}
/* #endif */

.sticky-summary {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sticky-submit-btn {
  height: 40px;
  line-height: 40px;
  font-size: 14px;
  padding: 0 18px;
  flex-shrink: 0;
}

/* 关怀大字模式 */
.is-care-mode .section-title,
.is-care-mode .preview-name,
.is-care-mode .target-name {
  font-size: 18px;
}

.is-care-mode .field-label,
.is-care-mode .picker-row-label,
.is-care-mode .toggle-title {
  font-size: 15px;
}

.is-care-mode .field-input,
.is-care-mode .picker-row-val,
.is-care-mode .unit-trigger-val,
.is-care-mode .seg-text {
  font-size: 16px;
}

.is-care-mode .sticky-submit-btn {
  height: 46px;
  line-height: 46px;
  font-size: 16px;
}
</style>
