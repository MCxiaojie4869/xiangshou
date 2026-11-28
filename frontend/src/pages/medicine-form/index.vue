<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";
import { addBatchApi } from "@/api/batch";
import {
  createMedicineApi,
  getMedicineDetailApi,
  updateMedicineApi,
  uploadMedicinePhotoApi,
} from "@/api/medicine";
import { resolveMediaUrl } from "@/api/request";
import type { MedicineDetailOut, PhotoAnnotationItem, TargetGroup } from "@/api/types";
import MedicinePhotoAnnotator from "@/components/MedicinePhotoAnnotator.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUserStore } from "@/stores/user";
import {
  OPEN_SHELF_PRESETS,
  PRESET_CATEGORIES,
  PRESET_LOCATIONS,
  PRESET_UNITS,
  TARGET_GROUPS,
  addDaysIso,
  computePreviewEffectiveDate,
  getTodayIso,
} from "@/utils/format";
import { compressImageToBase64 } from "@/utils/image";

const userStore = useUserStore();
const medicineStore = useMedicineStore();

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

const medForm = reactive({
  name: "",
  category: "感冒解热",
  location: "客厅药箱",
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
  if (mode.value === "edit") return "保存药品档案";
  if (mode.value === "batch") return "确认补录新批次";
  return includeInitialBatch.value ? "保存档案并入库" : "仅保存药品档案";
});

const locationChipOptions = computed<string[]>(() => {
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const loc of [
    ...PRESET_LOCATIONS,
    ...(medicineStore.dashboard?.locations || []),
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
  ready.value = true;
  if (!medicineStore.dashboard) {
    medicineStore.fetchDashboard().catch(() => undefined);
  }

  if ((mode.value === "edit" || mode.value === "batch") && medId.value > 0 && !prefilled.value) {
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
        photoAnnotations.value = (detail.photo_annotations || []).map((p) => ({ ...p }));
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
    uni.showToast({ title: "请填写或选择症状分类", icon: "none" });
    return;
  }
  if (!medForm.location.trim()) {
    uni.showToast({ title: "请填写或选择存放位置", icon: "none" });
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
  <view v-if="ready" class="form-page">
    <!-- 补录批次时顶部显示关联药品摘要 -->
    <view v-if="mode === 'batch' && loadedMed" class="card target-med-card">
      <text class="target-label">正在为以下药品补录新批号：</text>
      <text class="target-name">{{ loadedMed.name }}</text>
      <text class="target-meta">
        {{ loadedMed.category }} · {{ loadedMed.location }} · 当前可用 {{ loadedMed.available_qty }} {{ loadedMed.unit || "" }}
      </text>
    </view>

    <!-- 药品实物照片与图上标记（选填） -->
    <view v-if="mode !== 'batch'" class="card form-card">
      <view class="batch-header">
        <text class="section-title">药品实物照片与图上标记（选填）</text>
        <view v-if="photoPreview" class="photo-ops-row">
          <text class="toggle-link" @click="chooseMedicinePhoto">更换照片</text>
          <text class="photo-clear-link" @click="clearMedicinePhoto">清除</text>
        </view>
      </view>

      <view v-if="photoPreview" class="photo-annotator-box">
        <MedicinePhotoAnnotator
          :image-url="photoPreview"
          :annotations="photoAnnotations"
          :editable="true"
          :show-zoom="false"
          @update:annotations="photoAnnotations = $event"
        />
      </view>
      <view
        v-else
        class="photo-upload-box xs-pressable"
        @click="chooseMedicinePhoto"
      >
        <text class="photo-upload-plus">+</text>
        <text class="photo-upload-title">拍照 / 上传药品实物照</text>
        <text class="photo-upload-sub">可将药盒手写标记拍进去，也支持在图上落点标注</text>
      </view>
    </view>

    <!-- 药品主档表单 -->
    <view v-if="mode !== 'batch'" class="card form-card">
      <text class="section-title">药品基础档案</text>

      <view class="field-group">
        <text class="field-label">药品名称 *</text>
        <input
          v-model="medForm.name"
          class="field-input"
          type="text"
          placeholder="如：布洛芬缓释胶囊"
        />
      </view>

      <view class="field-group">
        <text class="field-label">症状分类 *</text>
        <input
          v-model="medForm.category"
          class="field-input"
          type="text"
          placeholder="输入或点击下方常用分类"
        />
        <view class="chip-grid">
          <text
            v-for="cat in PRESET_CATEGORIES"
            :key="cat"
            class="select-chip"
            :class="{ 'is-active': medForm.category === cat }"
            @click="medForm.category = cat"
          >
            {{ cat }}
          </text>
        </view>
      </view>

      <view class="field-group">
        <text class="field-label">药箱存放位置 *</text>
        <input
          v-model="medForm.location"
          class="field-input"
          type="text"
          placeholder="输入或点击下方存放分区"
        />
        <view class="chip-grid">
          <text
            v-for="loc in locationChipOptions"
            :key="loc"
            class="select-chip"
            :class="{ 'is-active': medForm.location === loc }"
            @click="medForm.location = loc"
          >
            {{ loc }}
          </text>
        </view>
      </view>

      <view class="field-group">
        <text class="field-label">适用人群 *</text>
        <view class="chip-grid">
          <text
            v-for="tg in TARGET_GROUPS"
            :key="tg"
            class="select-chip"
            :class="{ 'is-active': medForm.targetGroup === tg }"
            @click="medForm.targetGroup = tg"
          >
            {{ tg }}
          </text>
        </view>
      </view>

      <view class="field-group">
        <text class="field-label">低于多少提醒补货</text>
        <input
          v-model="medForm.minStock"
          class="field-input"
          type="number"
          placeholder="剩余少于等于该数量时自动提醒补货（默认 1）"
        />
      </view>

      <view class="field-group">
        <text class="field-label">69 条形码（选填）</text>
        <input
          v-model="medForm.barcode"
          class="field-input"
          type="text"
          placeholder="例如：6901234567890"
        />
      </view>

      <view class="field-group">
        <text class="field-label">国药准字（选填）</text>
        <input
          v-model="medForm.approvalNumber"
          class="field-input"
          type="text"
          placeholder="例如：国药准字H10900089"
        />
      </view>
    </view>

    <!-- 批次入库表单 -->
    <view v-if="mode === 'create' || mode === 'batch'" class="card form-card">
      <view class="batch-header">
        <text class="section-title">
          {{ mode === "batch" ? "新批号库存信息" : "首批库存入库" }}
        </text>
        <text
          v-if="mode === 'create'"
          class="toggle-link"
          @click="includeInitialBatch = !includeInitialBatch"
        >
          {{ includeInitialBatch ? "仅建档不入库" : "启用首批入库" }}
        </text>
      </view>

      <template v-if="mode === 'batch' || includeInitialBatch">
        <view class="row-2">
          <view class="field-group flex-1">
            <text class="field-label">入库数量 *</text>
            <input
              v-model="batchForm.qty"
              class="field-input"
              type="digit"
              placeholder="如：2"
            />
          </view>
          <view class="field-group flex-1">
            <text class="field-label">单位 *</text>
            <input
              v-model="batchForm.unit"
              class="field-input"
              type="text"
              placeholder="如：盒/粒/瓶"
            />
          </view>
        </view>

        <view class="chip-grid unit-chips">
          <text
            v-for="u in PRESET_UNITS"
            :key="u"
            class="select-chip"
            :class="{ 'is-active': batchForm.unit === u }"
            @click="batchForm.unit = u"
          >
            {{ u }}
          </text>
        </view>

        <view class="field-group">
          <text class="field-label">包装有效期至 *</text>
          <picker
            mode="date"
            :value="batchForm.expireDate"
            @change="onExpireDateChange"
          >
            <view class="picker-box">
              <text class="picker-val">{{ batchForm.expireDate }}</text>
              <text class="picker-hint">选择日期</text>
            </view>
          </picker>
        </view>

        <view class="opened-toggle-row" @click="toggleOpened">
          <view>
            <text class="toggle-title">是否已开封使用</text>
            <text class="toggle-sub">滴眼液/糖浆等开封后有效天数会缩短</text>
          </view>
          <text
            class="toggle-pill"
            :class="{ 'is-on': batchForm.isOpened }"
          >
            {{ batchForm.isOpened ? "已开封" : "未开封" }}
          </text>
        </view>

        <view v-if="batchForm.isOpened" class="opened-panel">
          <view class="field-group">
            <text class="field-label">首次开封日期</text>
            <picker
              mode="date"
              :value="batchForm.openedAt"
              @change="onOpenedDateChange"
            >
              <view class="picker-box">
                <text class="picker-val">{{ batchForm.openedAt }}</text>
                <text class="picker-hint">选择日期</text>
              </view>
            </picker>
          </view>

          <view class="field-group">
            <text class="field-label">开封后有效天数</text>
            <input
              v-model="batchForm.openShelfDays"
              class="field-input"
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

        <view class="field-group">
          <text class="field-label">入库备注（选填）</text>
          <input
            v-model="batchForm.note"
            class="field-input"
            type="text"
            placeholder="如：药店新购入、备用补充"
          />
        </view>
      </template>
    </view>

    <button
      class="btn-primary submit-btn"
      :disabled="submitting"
      @click="handleSubmit"
    >
      {{ submitButtonText }}
    </button>
  </view>
</template>

<style scoped>
.form-page {
  min-height: 100vh;
  background-color: var(--bg-page);
  padding: 14px 14px 36px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.target-med-card {
  background-color: var(--color-primary-soft);
  border-color: #B4DDD8;
}

.target-label {
  display: block;
  font-size: 12px;
  color: var(--color-primary-dark);
}

.target-name {
  display: block;
  font-size: 18px;
  font-weight: 700;
  color: var(--text-main);
  margin: 2px 0;
}

.target-meta {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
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

.toggle-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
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
}

.row-2 {
  display: flex;
  gap: 10px;
}

.flex-1 {
  flex: 1;
}

.chip-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 2px;
}

.unit-chips {
  margin-top: -4px;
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

.opened-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border-radius: 10px;
  background-color: #F6F8F7;
  border: 1px solid var(--border-line);
  cursor: pointer;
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

.toggle-pill {
  font-size: 12px;
  font-weight: 700;
  padding: 4px 10px;
  border-radius: 999px;
  background-color: #E2EAE6;
  color: var(--text-secondary);
}

.toggle-pill.is-on {
  background-color: var(--status-warning-bg);
  color: var(--status-warning);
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

.preview-line {
  font-size: 13px;
  font-weight: 700;
  color: var(--status-warning);
}

.submit-btn {
  width: 100%;
  margin-top: 4px;
}

.photo-ops-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.photo-clear-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-urgent);
}

.photo-annotator-box {
  margin-top: 2px;
}

.photo-upload-box {
  border: 1.5px dashed #8EC2B9;
  border-radius: 12px;
  background-color: #F4FAF8;
  padding: 18px 14px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}

.photo-upload-plus {
  font-size: 24px;
  font-weight: 700;
  color: var(--color-primary);
  line-height: 1;
}

.photo-upload-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.photo-upload-sub {
  font-size: 11px;
  color: var(--text-secondary);
  text-align: center;
}
</style>
