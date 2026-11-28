<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";
import { discardBatchApi, openBatchApi } from "@/api/batch";
import { listLocationPhotosApi } from "@/api/family";
import { listHealthProfilesApi } from "@/api/healthProfile";
import {
  deleteMedicineApi,
  getMedicineDetailApi,
  takeMedicineApi,
  updateMedicineApi,
  updateMedicinePhotoApi,
} from "@/api/medicine";
import { resolveMediaUrl } from "@/api/request";
import type {
  BatchOut,
  HealthProfileOut,
  LocationPhotoOut,
  MedicineDetailOut,
  PhotoAnnotationItem,
  TakeMedicineResponse,
} from "@/api/types";
import BatchCard from "@/components/BatchCard.vue";
import LocationPhotoModal from "@/components/LocationPhotoModal.vue";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import MedicinePhotoAnnotator from "@/components/MedicinePhotoAnnotator.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import {
  OPEN_SHELF_PRESETS,
  PRESET_LOCATIONS,
  computePreviewEffectiveDate,
  formatQty,
  getTodayIso,
} from "@/utils/format";
import { compressImageToBase64 } from "@/utils/image";
import { getCategoryIcon } from "@/utils/safetyGuides";

const userStore = useUserStore();
const medicineStore = useMedicineStore();
const uiStore = useUiStore();

const medId = ref(0);
const ready = ref(false);
const loading = ref(false);
const detail = ref<MedicineDetailOut | null>(null);

// FEFO take modal state
const showTakeModal = ref(false);
const takeAmount = ref("1");
const takeNote = ref("");
const taking = ref(false);
const healthProfiles = ref<HealthProfileOut[]>([]);
const selectedPatientId = ref<number | null>(null);

// FEFO result modal state
const showTakeResultModal = ref(false);
const takeResult = ref<TakeMedicineResponse | null>(null);

// Mark opened modal state
const showOpenModal = ref(false);
const targetBatch = ref<BatchOut | null>(null);
const openForm = reactive({
  openedAt: getTodayIso(),
  openShelfDays: "28",
  note: "",
});
const opening = ref(false);

// Discard modal state
const showDiscardModal = ref(false);
const discardNote = ref("");
const discarding = ref(false);

// Physical photo & pin annotation state
const editingPins = ref(false);
const draftPins = ref<PhotoAnnotationItem[]>([]);
const savingPhoto = ref(false);
const showPhotoZoomModal = ref(false);

// Storage location scene photo & quick-move state
const locationPhotos = ref<LocationPhotoOut[]>([]);
const showLocationModal = ref(false);
const showMoveLocationModal = ref(false);
const moveLocationInput = ref("");
const movingLocation = ref(false);

const resolvedPhotoUrl = computed(() =>
  resolveMediaUrl(detail.value?.image_url),
);

const currentLocationPhoto = computed<LocationPhotoOut | null>(() => {
  const loc = detail.value?.location?.trim();
  if (!loc) return null;
  return locationPhotos.value.find((p) => p.location_name === loc) || null;
});

const allLocationOptions = computed<string[]>(() => {
  const seen = new Set<string>();
  const ordered: string[] = [];
  const candidates = [
    detail.value?.location,
    ...PRESET_LOCATIONS,
    ...(medicineStore.dashboard?.locations || []),
    ...locationPhotos.value.map((p) => p.location_name),
  ];
  for (const raw of candidates) {
    const clean = (raw || "").trim();
    if (clean && !seen.has(clean)) {
      seen.add(clean);
      ordered.push(clean);
    }
  }
  return ordered;
});

const nextFefoBatchId = computed(() => {
  if (!detail.value) return null;
  const first = detail.value.batches.find(
    (b) => b.qty > 0 && b.status !== "EXPIRED",
  );
  return first ? first.id : null;
});

const previewEffectiveDate = computed(() => {
  if (!targetBatch.value) return "";
  return computePreviewEffectiveDate(
    targetBatch.value.expire_date,
    openForm.openedAt,
    Number(openForm.openShelfDays),
  );
});

const selectedPatientProfile = computed<HealthProfileOut | null>(() => {
  if (selectedPatientId.value === null) return null;
  return (
    healthProfiles.value.find((item) => item.id === selectedPatientId.value) ||
    null
  );
});

const patientSafetyTip = computed<string>(() => {
  const p = selectedPatientProfile.value;
  if (!p) return "";
  const parts: string[] = [];
  if (p.allergies.length > 0) {
    parts.push(`过敏史：${p.allergies.join("、")}`);
  }
  if (p.special_status) {
    parts.push(p.special_status);
  }
  if (detail.value && p.age_group && detail.value.target_group !== p.age_group) {
    if (p.age_group === "儿童专用") {
      parts.push(
        `本品标示「${detail.value.target_group}」，儿童用药前请核对儿科剂量或遵医嘱`,
      );
    } else if (detail.value.target_group !== "成人通用") {
      parts.push(
        `本品适用「${detail.value.target_group}」（与该成员「${p.age_group}」不同）`,
      );
    }
  }
  return parts.join(" · ");
});

onLoad((options) => {
  medId.value = Number(options?.id || 0);
});

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  ready.value = true;
  if (medId.value > 0) {
    await loadDetail();
  }
  listHealthProfilesApi()
    .then((list) => {
      healthProfiles.value = list;
    })
    .catch(() => undefined);
  refreshLocationPhotos();
});

async function refreshLocationPhotos(): Promise<void> {
  try {
    locationPhotos.value = await listLocationPhotosApi();
  } catch {
    // non-blocking
  }
}

function openMoveLocationModal(): void {
  if (!detail.value) return;
  moveLocationInput.value = detail.value.location || "";
  if (!medicineStore.dashboard) {
    medicineStore.fetchDashboard().catch(() => undefined);
  }
  showMoveLocationModal.value = true;
}

function hasPhotoForLocation(loc: string): boolean {
  return locationPhotos.value.some((p) => p.location_name === loc);
}

async function submitMoveLocation(targetLoc?: string): Promise<void> {
  if (!detail.value || movingLocation.value) return;
  const nextLoc = (typeof targetLoc === "string" ? targetLoc : moveLocationInput.value).trim();
  if (!nextLoc) {
    uni.showToast({ title: "请输入或选择存放位置", icon: "none" });
    return;
  }
  if (nextLoc.length > 50) {
    uni.showToast({ title: "位置名称请控制在 50 字以内", icon: "none" });
    return;
  }
  if (nextLoc === detail.value.location) {
    showMoveLocationModal.value = false;
    return;
  }
  movingLocation.value = true;
  try {
    detail.value = await updateMedicineApi(medId.value, { location: nextLoc });
    showMoveLocationModal.value = false;
    showLocationModal.value = false;
    medicineStore.fetchDashboard().catch(() => undefined);
    uni.showToast({ title: `已移至「${nextLoc}」`, icon: "success" });
  } catch {
    // error toast handled in request wrapper
  } finally {
    movingLocation.value = false;
  }
}

async function loadDetail(): Promise<void> {
  loading.value = true;
  try {
    detail.value = await getMedicineDetailApi(medId.value);
  } finally {
    loading.value = false;
  }
}

function openTakeModal(): void {
  if (!detail.value || detail.value.available_qty <= 0) {
    uni.showToast({ title: "暂无未过期可用库存", icon: "none" });
    return;
  }
  takeAmount.value = detail.value.available_qty < 1 ? formatQty(detail.value.available_qty) : "1";
  takeNote.value = "";
  selectedPatientId.value = null;
  showTakeModal.value = true;
}

function adjustTakeAmount(delta: number): void {
  const current = Number(takeAmount.value) || 0;
  const next = Math.max(0.5, Math.round((current + delta) * 100) / 100);
  if (detail.value && next > detail.value.available_qty) {
    takeAmount.value = formatQty(detail.value.available_qty);
    return;
  }
  takeAmount.value = formatQty(next);
}

async function submitTake(): Promise<void> {
  const amount = Number(takeAmount.value);
  if (!Number.isFinite(amount) || amount <= 0) {
    uni.showToast({ title: "请输入大于 0 的取用数量", icon: "none" });
    return;
  }
  taking.value = true;
  try {
    const res = await takeMedicineApi(medId.value, {
      amount,
      note: takeNote.value.trim() || undefined,
      patient_profile_id: selectedPatientId.value ?? undefined,
    });
    showTakeModal.value = false;
    takeResult.value = res;
    showTakeResultModal.value = true;
    await loadDetail();
  } catch {
    // error toast handled in request wrapper
  } finally {
    taking.value = false;
  }
}

function openMarkOpenedModal(batch: BatchOut): void {
  targetBatch.value = batch;
  openForm.openedAt = batch.opened_at || getTodayIso();
  openForm.openShelfDays = batch.open_shelf_days ? String(batch.open_shelf_days) : "28";
  openForm.note = "";
  showOpenModal.value = true;
}

function onOpenedDateChange(e: { detail: { value: string } }): void {
  openForm.openedAt = e.detail.value;
}

function selectShelfPreset(days: number): void {
  openForm.openShelfDays = String(days);
}

async function submitOpenBatch(): Promise<void> {
  if (!targetBatch.value) return;
  const days = Math.floor(Number(openForm.openShelfDays));
  if (!Number.isFinite(days) || days <= 0) {
    uni.showToast({ title: "开封后有效天数必须大于 0", icon: "none" });
    return;
  }
  opening.value = true;
  try {
    await openBatchApi(targetBatch.value.id, {
      opened_at: openForm.openedAt || getTodayIso(),
      open_shelf_days: days,
      note: openForm.note.trim() || undefined,
    });
    showOpenModal.value = false;
    uni.showToast({ title: "已更新开封效期", icon: "success" });
    await loadDetail();
  } catch {
    // handled in request wrapper
  } finally {
    opening.value = false;
  }
}

function openDiscardModal(batch: BatchOut): void {
  targetBatch.value = batch;
  discardNote.value = batch.status === "EXPIRED" ? "过期清理" : "废弃清理";
  showDiscardModal.value = true;
}

async function submitDiscard(): Promise<void> {
  if (!targetBatch.value) return;
  discarding.value = true;
  try {
    await discardBatchApi(targetBatch.value.id, {
      note: discardNote.value.trim() || undefined,
    });
    showDiscardModal.value = false;
    uni.showToast({ title: "已清理该批次库存", icon: "success" });
    await loadDetail();
  } catch {
    // handled in request wrapper
  } finally {
    discarding.value = false;
  }
}

function goAddBatch(): void {
  uni.navigateTo({
    url: `/pages/medicine-form/index?mode=batch&medId=${medId.value}`,
  });
}

function goEditMedicine(): void {
  uni.navigateTo({
    url: `/pages/medicine-form/index?mode=edit&medId=${medId.value}`,
  });
}

function goAiSafety(): void {
  uni.navigateTo({
    url: `/pages/ai-assistant/index?tab=safety&medId=${medId.value}`,
  });
}

function goAiLeaflet(): void {
  uni.navigateTo({
    url: `/pages/ai-assistant/index?tab=leaflet&medId=${medId.value}`,
  });
}

function startEditPins(): void {
  draftPins.value = (detail.value?.photo_annotations || []).map((p) => ({
    ...p,
  }));
  editingPins.value = true;
}

function cancelEditPins(): void {
  editingPins.value = false;
  draftPins.value = [];
}

async function savePins(): Promise<void> {
  if (!detail.value || savingPhoto.value) return;
  savingPhoto.value = true;
  try {
    detail.value = await updateMedicinePhotoApi(medId.value, {
      photo_annotations: draftPins.value,
    });
    editingPins.value = false;
    uni.showToast({ title: "已保存图片标记", icon: "success" });
  } catch {
    // handled in request wrapper
  } finally {
    savingPhoto.value = false;
  }
}

function handleUploadOrReplacePhoto(): void {
  if (savingPhoto.value) return;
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
      savingPhoto.value = true;
      try {
        const compressed = await compressImageToBase64(path, 800, 0.78);
        const currentPins = editingPins.value
          ? draftPins.value
          : detail.value?.photo_annotations || [];
        detail.value = await updateMedicinePhotoApi(medId.value, {
          image_base64: compressed,
          photo_annotations: currentPins,
        });
        uni.showToast({ title: "已保存实物照片", icon: "success" });
      } catch (err) {
        uni.showToast({
          title: err instanceof Error ? err.message : "上传失败",
          icon: "none",
        });
      } finally {
        savingPhoto.value = false;
      }
    },
  });
}

function handleClearPhoto(): void {
  if (savingPhoto.value || !detail.value?.image_url) return;
  uni.showModal({
    title: "移除实物照片",
    content: "确认移除该药品的实物对照照片及其图上标记吗？",
    confirmColor: "#A61B1B",
    success: async (res) => {
      if (!res.confirm) return;
      savingPhoto.value = true;
      try {
        detail.value = await updateMedicinePhotoApi(medId.value, {
          clear_photo: true,
        });
        editingPins.value = false;
        draftPins.value = [];
        uni.showToast({ title: "已移除实物照", icon: "none" });
      } catch {
        // handled in request wrapper
      } finally {
        savingPhoto.value = false;
      }
    },
  });
}

function confirmDeleteMedicine(): void {
  if (!detail.value) return;
  uni.showModal({
    title: "确认删除药品",
    content: `确定要删除「${detail.value.name}」及其所有批次吗？历史操作流水将保留。`,
    confirmColor: "#A61B1B",
    success: async (res) => {
      if (!res.confirm) return;
      try {
        await deleteMedicineApi(medId.value);
        uni.showToast({ title: "药品已删除", icon: "success" });
        setTimeout(() => {
          uni.reLaunch({ url: "/pages/home/index" });
        }, 250);
      } catch {
        // handled in request wrapper
      }
    },
  });
}
</script>

<template>
  <view
    v-if="ready"
    class="detail-page"
    :class="{ 'is-care-mode': uiStore.careMode }"
  >
    <view v-if="loading && !detail" class="loading-box">
      <text class="loading-text">正在加载药品详情...</text>
    </view>

    <template v-else-if="detail">
      <!-- 主档案卡片 -->
      <view class="card profile-card xs-fade-up">
        <view class="profile-top">
          <view class="title-with-icon">
            <view class="cat-icon-box">
              <image
                :src="getCategoryIcon(detail.category)"
                class="cat-icon"
                mode="aspectFit"
              />
            </view>
            <text class="med-title">{{ detail.name }}</text>
          </view>
          <StatusBadge :status="detail.status" />
        </view>

        <view class="tag-row">
          <text class="meta-tag">{{ detail.category }}</text>
          <text
            class="meta-tag loc-tag-clickable xs-pressable"
            @click="showLocationModal = true"
          >
            📍 {{ detail.location }} · {{ currentLocationPhoto ? "看收纳实景" : "配实景图" }}
          </text>
          <text
            class="meta-tag loc-move-clickable xs-pressable"
            data-testid="quick-move-location-btn"
            @click="openMoveLocationModal"
          >
            ⇄ 换位置
          </text>
          <text class="meta-tag">{{ detail.target_group }}</text>
          <text v-if="detail.is_low_stock" class="low-stock-tag">
            低于预警阈值
          </text>
        </view>

        <view v-if="detail.barcode || detail.approval_number" class="code-box">
          <text v-if="detail.barcode" class="code-line">
            69条码：{{ detail.barcode }}
          </text>
          <text v-if="detail.approval_number" class="code-line">
            批准文号：{{ detail.approval_number }}
          </text>
        </view>

        <view class="stock-summary-row">
          <view class="stock-cell">
            <text class="cell-label">未过期可用余量</text>
            <text class="cell-value">
              {{ formatQty(detail.available_qty) }} {{ detail.unit || "" }}
            </text>
          </view>
          <view class="stock-cell">
            <text class="cell-label">补货提醒线</text>
            <text class="cell-value">
              {{ detail.min_stock }} {{ detail.unit || "" }}
            </text>
          </view>
        </view>

        <view class="primary-actions">
          <button
            class="btn-primary take-btn xs-pressable"
            :disabled="detail.available_qty <= 0"
            @click="openTakeModal"
          >
            用药登记
          </button>
          <button class="btn-outline batch-btn xs-pressable" @click="goAddBatch">
            + 补录批次
          </button>
        </view>

        <view class="secondary-actions">
          <text class="text-action" @click="goEditMedicine">编辑药品档案</text>
          <text class="action-sep">|</text>
          <text class="text-action text-danger" @click="confirmDeleteMedicine">
            删除药品
          </text>
        </view>

        <view class="ai-quick-row">
          <view class="ai-quick-btn xs-pressable" @click="goAiSafety">
            <text class="ai-quick-text">AI 用药安全核查</text>
          </view>
          <view class="ai-quick-btn xs-pressable" @click="goAiLeaflet">
            <text class="ai-quick-text">拍说明书提炼</text>
          </view>
        </view>
      </view>

      <!-- 实物对照与图上标记卡片 -->
      <view class="card photo-card xs-fade-up">
        <view class="photo-head">
          <text class="photo-card-title">实物对照与图上标记</text>
          <view v-if="resolvedPhotoUrl" class="photo-ops-bar">
            <template v-if="editingPins">
              <text class="photo-op-save" @click="savePins">
                {{ savingPhoto ? "保存中..." : "保存标记" }}
              </text>
              <text class="photo-op-link" @click="cancelEditPins">取消</text>
            </template>
            <template v-else>
              <text class="photo-op-save" @click="startEditPins">📌 编辑标记</text>
              <text class="photo-op-link" @click="handleUploadOrReplacePhoto">
                更换照片
              </text>
              <text class="photo-op-danger" @click="handleClearPhoto">移除</text>
            </template>
          </view>
        </view>

        <MedicinePhotoAnnotator
          v-if="resolvedPhotoUrl"
          :image-url="resolvedPhotoUrl"
          :annotations="editingPins ? draftPins : detail.photo_annotations || []"
          :editable="editingPins"
          @update:annotations="draftPins = $event"
          @zoom="showPhotoZoomModal = true"
        />

        <view
          v-else
          class="photo-upload-empty xs-pressable"
          @click="handleUploadOrReplacePhoto"
        >
          <text class="photo-upload-empty-title">
            {{ savingPhoto ? "正在上传实物照片..." : "📷 拍一张药品实物照" }}
          </text>
          <text class="photo-upload-empty-sub">
            可把药盒手写标记拍进去，也支持图上加标注，取药防拿错
          </text>
        </view>
      </view>

      <!-- AI 说明书白话摘要 -->
      <view v-if="detail.leaflet_summary" class="card leaflet-card xs-fade-up">
        <view class="leaflet-head">
          <view class="leaflet-title-row">
            <text class="leaflet-badge">AI 提炼</text>
            <text class="leaflet-title">AI 说明书白话摘要</text>
          </view>
          <text class="leaflet-update" @click="goAiLeaflet">重新拍读 ›</text>
        </view>
        <view class="leaflet-grid">
          <view class="leaflet-item">
            <text class="leaflet-label">治什么</text>
            <text class="leaflet-val">{{ detail.leaflet_summary.indications }}</text>
          </view>
          <view class="leaflet-item">
            <text class="leaflet-label">怎么吃</text>
            <text class="leaflet-val">{{ detail.leaflet_summary.dosage }}</text>
          </view>
          <view class="leaflet-item leaflet-item-warn">
            <text class="leaflet-label leaflet-label-warn">谁不能吃 / 注意</text>
            <text class="leaflet-val">{{ detail.leaflet_summary.contraindications }}</text>
          </view>
          <view class="leaflet-item">
            <text class="leaflet-label">怎么保存</text>
            <text class="leaflet-val">{{ detail.leaflet_summary.storage }}</text>
          </view>
        </view>
        <MedicalDisclaimer variant="compact" />
      </view>

      <!-- 批次列表 -->
      <view class="section-header">
        <text class="section-title">批号库存列表</text>
        <text class="section-sub">按快过期顺序排列 · 自动优先消耗最前批次</text>
      </view>

      <view v-if="detail.batches.length === 0" class="card empty-batches">
        <text class="empty-batches-text">暂无批次记录，点击上方「+ 补录批次」入库</text>
      </view>

      <BatchCard
        v-for="(batch, idx) in detail.batches"
        :key="batch.id"
        :batch="batch"
        :index="idx"
        :is-next-fefo="batch.id === nextFefoBatchId"
        @open="openMarkOpenedModal"
        @discard="openDiscardModal"
      />

      <MedicalDisclaimer variant="compact" />
    </template>

    <!-- FEFO 取用弹窗 -->
    <view v-if="showTakeModal && detail" class="modal-mask xs-mask-in" @click="showTakeModal = false">
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">用药登记（自动优先拿快过期的一盒）</text>
        <text class="modal-desc">
          {{ detail.name }} · 当前未过期可用余量：{{ formatQty(detail.available_qty) }} {{ detail.unit || "" }}
        </text>

        <view v-if="resolvedPhotoUrl" class="take-photo-ref">
          <text class="take-photo-tip">
            取药前请对照实物药盒与标记，确认无误后再服用：
          </text>
          <MedicinePhotoAnnotator
            :image-url="resolvedPhotoUrl"
            :annotations="detail.photo_annotations || []"
            :compact="true"
            @zoom="showPhotoZoomModal = true"
          />
        </view>

        <view class="field-group">
          <text class="field-label">取用数量（{{ detail.unit || "份" }}）</text>
          <view class="stepper-row">
            <button class="step-btn" @click="adjustTakeAmount(-1)">-</button>
            <input
              v-model="takeAmount"
              class="step-input"
              type="digit"
              placeholder="请输入数量"
            />
            <button class="step-btn" @click="adjustTakeAmount(1)">+</button>
          </view>
        </view>

        <view v-if="healthProfiles.length > 0" class="field-group">
          <text class="field-label">本次用药人（选填 · 关联健康档案安全提示）</text>
          <view class="preset-row" style="margin-top: 2px">
            <text
              class="preset-chip"
              :class="{ 'is-active': selectedPatientId === null }"
              @click="selectedPatientId = null"
            >
              不指定
            </text>
            <text
              v-for="hp in healthProfiles"
              :key="hp.id"
              class="preset-chip"
              :class="{ 'is-active': selectedPatientId === hp.id }"
              @click="selectedPatientId = hp.id"
            >
              {{ hp.name }}
            </text>
          </view>
          <view v-if="patientSafetyTip" class="patient-alert-box">
            <text class="patient-alert-text">⚠ 注意：{{ patientSafetyTip }}</text>
          </view>
        </view>

        <view class="field-group">
          <text class="field-label">取用备注（选填）</text>
          <input
            v-model="takeNote"
            class="modal-input"
            type="text"
            placeholder="如：感冒发热应急取用"
          />
        </view>

        <MedicalDisclaimer variant="compact" />

        <view class="modal-footer">
          <button class="btn-outline modal-btn" @click="showTakeModal = false">
            取消
          </button>
          <button
            class="btn-primary modal-btn"
            :disabled="taking"
            @click="submitTake"
          >
            {{ taking ? "扣减中..." : "确认按 FEFO 扣减" }}
          </button>
        </view>
      </view>
    </view>

    <!-- FEFO 扣减结果展示弹窗 -->
    <view
      v-if="showTakeResultModal && takeResult"
      class="modal-mask xs-mask-in"
      @click="showTakeResultModal = false"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">FEFO 自动扣减完成</text>
        <text class="modal-desc">
          {{ takeResult.patient_name ? `用药人：${takeResult.patient_name} · ` : "" }}本次共取用 {{ formatQty(takeResult.total_deducted) }}，剩余可用 {{ formatQty(takeResult.remaining_available_qty) }}：
        </text>

        <view class="deduction-list">
          <view
            v-for="item in takeResult.deductions"
            :key="item.batch_id"
            class="deduction-item"
          >
            <view class="deduction-top">
              <text class="deduction-batch">批次 #{{ item.batch_id }}</text>
              <text class="deduction-amt">
                扣减 -{{ formatQty(item.deducted) }} {{ item.unit }}
              </text>
            </view>
            <text class="deduction-sub">
              有效截止日：{{ item.effective_expire_date }} · 该批剩余 {{ formatQty(item.remaining_qty) }} {{ item.unit }}
            </text>
          </view>
        </view>

        <button class="btn-primary full-btn" @click="showTakeResultModal = false">
          知道了
        </button>
      </view>
    </view>

    <!-- 标记开封弹窗 -->
    <view
      v-if="showOpenModal && targetBatch"
      class="modal-mask xs-mask-in"
      @click="showOpenModal = false"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">标记开封与效期折算</text>
        <text class="modal-desc">
          批次 #{{ targetBatch.id }} · 原包装效期：{{ targetBatch.expire_date }}
        </text>

        <view class="field-group">
          <text class="field-label">首次开封日期</text>
          <picker
            mode="date"
            :value="openForm.openedAt"
            @change="onOpenedDateChange"
          >
            <view class="date-picker-box">
              <text class="date-picker-text">{{ openForm.openedAt }}</text>
              <text class="date-picker-hint">点击选择日期</text>
            </view>
          </picker>
        </view>

        <view class="field-group">
          <text class="field-label">开封后有效天数</text>
          <input
            v-model="openForm.openShelfDays"
            class="modal-input"
            type="number"
            placeholder="例如：28"
          />
          <view class="preset-row">
            <text
              v-for="preset in OPEN_SHELF_PRESETS"
              :key="preset.label"
              class="preset-chip"
              :class="{ 'is-active': Number(openForm.openShelfDays) === preset.days }"
              @click="selectShelfPreset(preset.days)"
            >
              {{ preset.label }}
            </text>
          </view>
        </view>

        <view class="preview-box">
          <text class="preview-label">折算后预计有效截止日：</text>
          <text class="preview-date">{{ previewEffectiveDate || "-" }}</text>
          <text class="preview-rule">
            （取“包装效期”与“开封日 + 有效天数”的较早日期）
          </text>
        </view>

        <view class="field-group">
          <text class="field-label">备注（选填）</text>
          <input
            v-model="openForm.note"
            class="modal-input"
            type="text"
            placeholder="如：首次滴眼开封"
          />
        </view>

        <view class="modal-footer">
          <button class="btn-outline modal-btn" @click="showOpenModal = false">
            取消
          </button>
          <button
            class="btn-primary modal-btn"
            :disabled="opening"
            @click="submitOpenBatch"
          >
            {{ opening ? "保存中..." : "确认开封" }}
          </button>
        </view>
      </view>
    </view>

    <!-- 过期/废弃清理弹窗 -->
    <view
      v-if="showDiscardModal && targetBatch"
      class="modal-mask xs-mask-in"
      @click="showDiscardModal = false"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">
          {{ targetBatch.status === "EXPIRED" ? "过期批次清理" : "废弃批次清理" }}
        </text>
        <text class="modal-desc">
          将把批次 #{{ targetBatch.id }}（当前 {{ formatQty(targetBatch.qty) }} {{ targetBatch.unit }}）清零并记入清理台账。
        </text>

        <view class="field-group">
          <text class="field-label">清理备注</text>
          <input
            v-model="discardNote"
            class="modal-input"
            type="text"
            placeholder="填写清理原因"
          />
        </view>

        <view class="modal-footer">
          <button class="btn-outline modal-btn" @click="showDiscardModal = false">
            取消
          </button>
          <button
            class="btn-danger-solid modal-btn"
            :disabled="discarding"
            @click="submitDiscard"
          >
            {{ discarding ? "清理中..." : "确认清零清理" }}
          </button>
        </view>
      </view>
    </view>

    <!-- 实物对照大图弹窗（保留图钉标记） -->
    <view
      v-if="showPhotoZoomModal && resolvedPhotoUrl && detail"
      class="modal-mask zoom-modal-mask xs-mask-in"
      @click="showPhotoZoomModal = false"
    >
      <view class="modal-card zoom-modal-card xs-pop-in" @click.stop>
        <view class="zoom-head">
          <text class="modal-title">{{ detail.name }} · 实物对照</text>
          <text class="zoom-close" @click="showPhotoZoomModal = false">关闭</text>
        </view>
        <MedicinePhotoAnnotator
          :image-url="resolvedPhotoUrl"
          :annotations="detail.photo_annotations || []"
          :show-zoom="false"
        />
      </view>
    </view>

    <LocationPhotoModal
      v-if="detail"
      :visible="showLocationModal"
      :locations="allLocationOptions"
      :initial-location="detail.location"
      :current-medicine-location="detail.location"
      :can-switch-medicine-location="true"
      @close="showLocationModal = false"
      @updated="refreshLocationPhotos"
      @move-location="submitMoveLocation"
    />

    <!-- 快速调整存放位置弹窗 -->
    <view
      v-if="showMoveLocationModal && detail"
      class="modal-mask xs-mask-in"
      @click="!movingLocation && (showMoveLocationModal = false)"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">调整药品存放位置</text>
        <text class="modal-desc">
          当前「{{ detail.name }}」存放在：{{ detail.location }}
        </text>

        <view class="field-group">
          <text class="field-label">快捷选择家庭药箱分区</text>
          <view class="move-chip-wrap">
            <view
              v-for="loc in allLocationOptions"
              :key="loc"
              class="move-loc-chip xs-pressable"
              :class="{ 'is-active': moveLocationInput.trim() === loc }"
              :data-move-loc="loc"
              @click="moveLocationInput = loc"
            >
              <text class="move-loc-text">{{ loc }}</text>
              <text v-if="hasPhotoForLocation(loc)" class="move-loc-has">图</text>
            </view>
          </view>
        </view>

        <view class="field-group">
          <text class="field-label">或输入自定义位置</text>
          <input
            v-model="moveLocationInput"
            class="modal-input"
            type="text"
            maxlength="50"
            placeholder="如：玄关右侧抽屉"
          />
        </view>

        <view class="modal-footer">
          <button
            class="btn-outline modal-btn"
            :disabled="movingLocation"
            @click="showMoveLocationModal = false"
          >
            取消
          </button>
          <button
            class="btn-primary modal-btn xs-pressable"
            :disabled="movingLocation"
            data-testid="confirm-move-location-btn"
            @click="submitMoveLocation()"
          >
            {{ movingLocation ? "保存中..." : "确认移动位置" }}
          </button>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.detail-page {
  min-height: 100vh;
  background-color: var(--bg-page);
  padding: 14px 14px 32px;
}

.loading-box {
  padding: 40px 0;
  text-align: center;
}

.loading-text {
  font-size: 13px;
  color: var(--text-muted);
}

.profile-card {
  margin-bottom: 16px;
}

.profile-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.title-with-icon {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.cat-icon-box {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background-color: #EDF7F5;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.cat-icon {
  width: 21px;
  height: 21px;
}

.med-title {
  font-size: 19px;
  font-weight: 700;
  color: var(--text-main);
  flex: 1;
}

.tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.meta-tag {
  font-size: 12px;
  color: var(--text-secondary);
  background-color: #EEF3F1;
  padding: 3px 9px;
  border-radius: 6px;
}

.low-stock-tag {
  font-size: 12px;
  font-weight: 700;
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
  padding: 3px 9px;
  border-radius: 6px;
}

.code-box {
  background-color: #F7FAF9;
  border: 1px solid #E2EBE7;
  border-radius: 8px;
  padding: 8px 10px;
  margin-bottom: 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.code-line {
  font-size: 12px;
  color: var(--text-secondary);
}

.stock-summary-row {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
}

.stock-cell {
  flex: 1;
  background-color: #F6F8F7;
  border-radius: 10px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.cell-label {
  font-size: 11px;
  color: var(--text-secondary);
}

.cell-value {
  font-size: 18px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.primary-actions {
  display: flex;
  gap: 10px;
  margin-bottom: 12px;
}

.take-btn,
.batch-btn {
  flex: 1;
}

.secondary-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding-top: 10px;
  border-top: 1px solid #E9EFEC;
}

.text-action {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-primary-dark);
  padding: 2px 6px;
  cursor: pointer;
}

.text-danger {
  color: var(--status-urgent);
}

.loc-tag-clickable {
  background-color: #EDF7F5;
  color: var(--color-primary-dark);
  border: 1px solid #B7DCD4;
  font-weight: 700;
  cursor: pointer;
}

.loc-move-clickable {
  background-color: #FFF7ED;
  color: #B45309;
  border: 1px solid #FDE68A;
  font-weight: 700;
  cursor: pointer;
}

.move-chip-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.move-loc-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border-radius: 999px;
  background-color: #F4F7F6;
  border: 1px solid #DDE7E4;
  cursor: pointer;
}

.move-loc-chip.is-active {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
}

.move-loc-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-main);
}

.move-loc-chip.is-active .move-loc-text {
  color: #FFFFFF;
}

.move-loc-has {
  font-size: 10px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: #0D7A6F;
  padding: 1px 5px;
  border-radius: 999px;
}

.move-loc-chip.is-active .move-loc-has {
  background-color: rgba(255, 255, 255, 0.28);
}

.action-sep {
  color: var(--border-line);
}

.ai-quick-row {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}

.ai-quick-btn {
  flex: 1;
  text-align: center;
  background-color: #F0FAF7;
  border: 1px solid #C6E2DA;
  border-radius: 10px;
  padding: 8px 6px;
}

.ai-quick-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary-dark);
}

.leaflet-card {
  margin-bottom: 12px;
  border: 1px solid #C6E2DA;
  background-color: #FAFCFB;
}

.leaflet-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.leaflet-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.leaflet-badge {
  font-size: 10px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 2px 6px;
  border-radius: 999px;
}

.leaflet-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.leaflet-update {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  cursor: pointer;
}

.leaflet-grid {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 10px;
}

.leaflet-item {
  background-color: #FFFFFF;
  border: 1px solid #E2EBE7;
  border-radius: 10px;
  padding: 9px 11px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.leaflet-item-warn {
  background-color: #FFF8F6;
  border-color: #F5C6C6;
}

.leaflet-label {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.leaflet-label-warn {
  color: var(--status-urgent);
}

.leaflet-val {
  font-size: 13px;
  color: var(--text-primary);
  line-height: 1.5;
}

.section-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 10px;
  gap: 8px;
}

.section-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.section-sub {
  font-size: 11px;
  color: var(--text-muted);
}

.empty-batches {
  text-align: center;
  padding: 24px 12px;
}

.empty-batches-text {
  font-size: 13px;
  color: var(--text-muted);
}

.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 90;
  background-color: rgba(17, 24, 22, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.modal-card {
  width: 100%;
  max-width: 440px;
  max-height: 86vh;
  overflow-y: auto;
  background-color: #FFFFFF;
  border-radius: 14px;
  padding: 18px;
  box-shadow: 0 12px 32px rgba(17, 24, 22, 0.18);
}

.patient-alert-box {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  background-color: var(--status-urgent-bg);
  border: 1px solid #F2B8B5;
}

.patient-alert-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-urgent);
  line-height: 1.45;
}

.modal-title {
  display: block;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 4px;
}

.modal-desc {
  display: block;
  font-size: 13px;
  color: var(--text-secondary);
  margin-bottom: 14px;
}

.field-group {
  margin-bottom: 12px;
}

.field-label {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 6px;
}

.stepper-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.step-btn {
  margin: 0;
  width: 42px;
  height: 40px;
  line-height: 38px;
  background-color: #EEF3F1;
  color: var(--text-main);
  font-size: 18px;
  font-weight: 700;
  border-radius: 8px;
  padding: 0;
}

.step-input {
  flex: 1;
  height: 40px;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  text-align: center;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
  background-color: #F9FBFA;
}

.modal-input {
  width: 100%;
  height: 40px;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 12px;
  font-size: 14px;
  color: var(--text-main);
  background-color: #F9FBFA;
}

.date-picker-box {
  height: 40px;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 12px;
  background-color: #F9FBFA;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.date-picker-text {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-main);
}

.date-picker-hint {
  font-size: 12px;
  color: var(--color-primary);
}

.preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.preset-chip {
  font-size: 11px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 999px;
  background-color: #EEF3F1;
  color: var(--text-secondary);
}

.preset-chip.is-active {
  background-color: var(--color-primary);
  color: #FFFFFF;
}

.preview-box {
  background-color: #FEF7E6;
  border: 1px solid #F3D19E;
  border-radius: 10px;
  padding: 10px 12px;
  margin-bottom: 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.preview-label {
  font-size: 12px;
  color: var(--status-warning);
  font-weight: 600;
}

.preview-date {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.preview-rule {
  font-size: 11px;
  color: var(--text-secondary);
}

.modal-footer {
  display: flex;
  gap: 10px;
  margin-top: 14px;
}

.modal-btn {
  flex: 1;
}

.full-btn {
  width: 100%;
  margin-top: 8px;
}

.btn-danger-solid {
  background-color: var(--status-urgent);
  color: #FFFFFF;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  height: 42px;
  line-height: 42px;
  margin: 0;
}

.deduction-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}

.deduction-item {
  background-color: #F6F8F7;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 8px 10px;
}

.deduction-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 2px;
}

.deduction-batch {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.deduction-amt {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.deduction-sub {
  font-size: 12px;
  color: var(--text-secondary);
}

.is-care-mode .med-title,
.is-care-mode .cell-value {
  font-size: 22px;
}

.is-care-mode .cell-label,
.is-care-mode .leaflet-label,
.is-care-mode .section-sub {
  font-size: 14px;
}

.is-care-mode .leaflet-val,
.is-care-mode .text-action,
.is-care-mode .ai-quick-text,
.is-care-mode .modal-desc {
  font-size: 15px;
}

.is-care-mode .take-btn,
.is-care-mode .batch-btn {
  height: 48px;
  line-height: 46px;
  font-size: 16px;
}

.photo-card {
  margin-bottom: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.photo-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.photo-card-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.photo-ops-bar {
  display: flex;
  align-items: center;
  gap: 10px;
}

.photo-op-save {
  font-size: 12px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 3px 10px;
  border-radius: 999px;
  cursor: pointer;
}

.photo-op-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary-dark);
  cursor: pointer;
}

.photo-op-danger {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-urgent);
  cursor: pointer;
}

.photo-upload-empty {
  border: 1.5px dashed #8EC2B9;
  border-radius: 12px;
  background-color: #F4FAF8;
  padding: 16px 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  text-align: center;
  cursor: pointer;
}

.photo-upload-empty-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.photo-upload-empty-sub {
  font-size: 11px;
  color: var(--text-secondary);
}

.take-photo-ref {
  background-color: #F5FAF8;
  border: 1px solid #C8E2DC;
  border-radius: 10px;
  padding: 10px;
  margin-bottom: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.take-photo-tip {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.zoom-modal-mask {
  z-index: 120;
}

.zoom-modal-card {
  max-width: 480px;
}

.zoom-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.zoom-close {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary);
  padding: 4px 8px;
  cursor: pointer;
}
</style>
