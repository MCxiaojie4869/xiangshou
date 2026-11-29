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
import MedicineAvatar from "@/components/MedicineAvatar.vue";
import MedicinePhotoAnnotator from "@/components/MedicinePhotoAnnotator.vue";
import OptionPickerModal, {
  type PickerOptionItem,
} from "@/components/OptionPickerModal.vue";
import PatientPickerModal from "@/components/PatientPickerModal.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import {
  LOCATION_HINT_EXAMPLES,
  OPEN_SHELF_PRESETS,
  computePreviewEffectiveDate,
  formatQty,
  getTodayIso,
} from "@/utils/format";
import { compressImageToBase64 } from "@/utils/image";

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
const showPatientPicker = ref(false);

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
const movingLocation = ref(false);
const showMoreSheet = ref(false);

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

const moveLocationPickerOptions = computed<PickerOptionItem[]>(() =>
  allLocationOptions.value.map((loc) => ({
    value: loc,
    label: loc,
    badge: hasPhotoForLocation(loc) ? "实景图" : undefined,
  })),
);

const nearestExpirySummary = computed<{
  main: string;
  sub: string;
  tone: "safe" | "warn" | "danger" | "muted";
}>(() => {
  const batches = detail.value?.batches || [];
  const active = batches.find((b) => b.qty > 0 && b.status !== "EXPIRED");
  if (active) {
    const days = active.remaining_days;
    if (days <= 0) {
      return {
        main: days === 0 ? "今日到期" : "已过期",
        sub: active.effective_expire_date,
        tone: "danger",
      };
    }
    return {
      main: `剩 ${days} 天`,
      sub: active.effective_expire_date,
      tone: days <= 30 ? "warn" : "safe",
    };
  }
  const expiredWithQty = batches.find((b) => b.qty > 0);
  if (expiredWithQty) {
    return {
      main: "已过期",
      sub: expiredWithQty.effective_expire_date,
      tone: "danger",
    };
  }
  return {
    main: "暂无库存",
    sub: "可补录批次",
    tone: "muted",
  };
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

const takePatientDisplayText = computed<string>(() => {
  const p = selectedPatientProfile.value;
  if (!p) return "全家通用 · 点击指定本次用药人";
  return `${p.name}（${p.relation} · ${p.age_group}）`;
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
  if (!medicineStore.dashboard) {
    medicineStore.fetchDashboard().catch(() => undefined);
  }
  showMoveLocationModal.value = true;
}

function hasPhotoForLocation(loc: string): boolean {
  return locationPhotos.value.some((p) => p.location_name === loc);
}

async function submitMoveLocation(targetLoc: string): Promise<void> {
  if (!detail.value || movingLocation.value) return;
  const nextLoc = (targetLoc || "").trim();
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

function goEditFromMore(): void {
  showMoreSheet.value = false;
  goEditMedicine();
}

function openMoveFromMore(): void {
  showMoreSheet.value = false;
  openMoveLocationModal();
}

function clearPhotoFromMore(): void {
  showMoreSheet.value = false;
  handleClearPhoto();
}

function deleteFromMore(): void {
  showMoreSheet.value = false;
  confirmDeleteMedicine();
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

function adjustOpenShelfDays(delta: number): void {
  const current = Math.floor(Number(openForm.openShelfDays) || 0);
  openForm.openShelfDays = String(Math.max(1, current + delta));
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
      <!-- 深青质感主档案顶卡 -->
      <view class="detail-hero xs-fade-up" data-testid="detail-hero-card">
        <view class="hero-top">
          <view class="hero-avatar-frame">
            <MedicineAvatar
              :image-url="detail.image_url"
              :category="detail.category"
              :pin-count="detail.photo_annotations?.length || 0"
              size="lg"
              :clickable="Boolean(resolvedPhotoUrl)"
              @click="resolvedPhotoUrl && (showPhotoZoomModal = true)"
            />
          </view>

          <view class="hero-title-col">
            <view class="hero-name-row">
              <text class="hero-med-name">{{ detail.name }}</text>
              <view
                class="hero-more-btn xs-pressable"
                data-testid="detail-more-btn"
                @click="showMoreSheet = true"
              >
                <text class="hero-more-dots">⋯</text>
              </view>
            </view>

            <view class="hero-tag-row">
              <text class="hero-tag">{{ detail.category }}</text>
              <text class="hero-tag">{{ detail.target_group }}</text>
              <StatusBadge :status="detail.status" />
              <text v-if="detail.is_low_stock" class="hero-low-stock-pill">
                需补货
              </text>
            </view>
          </view>
        </view>

        <!-- 3 格核心数据指标 -->
        <view class="hero-metrics">
          <view class="hero-metric-cell">
            <text class="hero-metric-label">可用余量</text>
            <text class="hero-metric-val">
              {{ formatQty(detail.available_qty) }}
              <text class="hero-metric-unit">{{ detail.unit || "" }}</text>
            </text>
          </view>

          <view class="hero-metric-cell">
            <text class="hero-metric-label">最早效期</text>
            <text
              class="hero-metric-val"
              :class="`tone-${nearestExpirySummary.tone}`"
            >
              {{ nearestExpirySummary.main }}
            </text>
            <text class="hero-metric-sub">{{ nearestExpirySummary.sub }}</text>
          </view>

          <view class="hero-metric-cell">
            <text class="hero-metric-label">补货提醒线</text>
            <text class="hero-metric-val">
              {{ detail.min_stock }}
              <text class="hero-metric-unit">{{ detail.unit || "" }}</text>
            </text>
          </view>
        </view>

        <!-- 存放位置实景快捷条 -->
        <view class="hero-loc-bar">
          <view
            class="hero-loc-scene xs-pressable"
            data-testid="detail-location-scene-btn"
            @click="showLocationModal = true"
          >
            <text class="hero-loc-pin">📍 {{ detail.location }}</text>
            <text class="hero-loc-hint">
              {{ currentLocationPhoto ? "查看实景图 ›" : "拍实景图 ›" }}
            </text>
          </view>
          <view
            class="hero-loc-move xs-pressable"
            data-testid="quick-move-location-btn"
            @click="openMoveLocationModal"
          >
            <text class="hero-loc-move-text">⇄ 换位置</text>
          </view>
        </view>

        <view v-if="detail.barcode || detail.approval_number" class="hero-code-strip">
          <text v-if="detail.barcode" class="hero-code-item">
            69条码 {{ detail.barcode }}
          </text>
          <text v-if="detail.approval_number" class="hero-code-item">
            {{ detail.approval_number }}
          </text>
        </view>
      </view>

      <!-- 2 格 AI 智能辅助入口条 -->
      <view class="ai-tools-row xs-fade-up">
        <view
          class="card ai-tool-card xs-pressable"
          data-testid="detail-ai-safety-btn"
          @click="goAiSafety"
        >
          <view class="ai-tool-head">
            <text class="ai-tool-badge">AI 安全</text>
            <text class="ai-tool-arrow">›</text>
          </view>
          <text class="ai-tool-title">用药安全核查</text>
          <text class="ai-tool-sub">查成分冲突与家人禁忌</text>
        </view>

        <view
          class="card ai-tool-card xs-pressable"
          data-testid="detail-ai-leaflet-btn"
          @click="goAiLeaflet"
        >
          <view class="ai-tool-head">
            <text class="ai-tool-badge ai-tool-badge-alt">说明书</text>
            <text class="ai-tool-arrow">›</text>
          </view>
          <text class="ai-tool-title">拍说明书提炼</text>
          <text class="ai-tool-sub">生成大白话要点与注意</text>
        </view>
      </view>

      <!-- 轻量化实物对照与图上标记 -->
      <view class="card photo-card xs-fade-up">
        <template v-if="resolvedPhotoUrl">
          <view class="photo-head">
            <view class="photo-title-group">
              <text class="photo-card-title">实物对照</text>
              <text
                v-if="(detail.photo_annotations || []).length > 0"
                class="photo-pin-count"
              >
                📌 {{ detail.photo_annotations?.length }} 处标记
              </text>
            </view>
            <view class="photo-ops-bar">
              <template v-if="editingPins">
                <text class="photo-op-save" @click="savePins">
                  {{ savingPhoto ? "保存中..." : "保存标记" }}
                </text>
                <text class="photo-op-link" @click="cancelEditPins">取消</text>
              </template>
              <template v-else>
                <text class="photo-op-save" @click="startEditPins">📌 标记</text>
                <text class="photo-op-link" @click="handleUploadOrReplacePhoto">
                  更换
                </text>
              </template>
            </view>
          </view>

          <MedicinePhotoAnnotator
            :image-url="resolvedPhotoUrl"
            :annotations="editingPins ? draftPins : detail.photo_annotations || []"
            :editable="editingPins"
            @update:annotations="draftPins = $event"
            @zoom="showPhotoZoomModal = true"
          />
        </template>

        <view
          v-else
          class="photo-empty-strip xs-pressable"
          @click="handleUploadOrReplacePhoto"
        >
          <view class="photo-empty-left">
            <text class="photo-empty-title">
              {{ savingPhoto ? "正在上传实物照片..." : "📷 拍一张药品实物照" }}
            </text>
            <text class="photo-empty-sub">
              支持图上打手写重点标记，取药对照防拿错
            </text>
          </view>
          <text class="photo-empty-action">去拍摄 ›</text>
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
        <MedicalDisclaimer variant="leaflet" />
      </view>

      <!-- 批次列表 -->
      <view class="section-header">
        <text class="section-title">批号库存列表</text>
        <text class="section-sub">按快过期顺序排列 · 自动优先消耗最前批次</text>
      </view>

      <view v-if="detail.batches.length === 0" class="card empty-batches">
        <text class="empty-batches-text">暂无批次记录，点击底部「+ 补录批次」入库</text>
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

    <!-- 吸底固定主操作栏 -->
    <view v-if="detail" class="sticky-detail-bar" data-testid="sticky-detail-bar">
      <button
        class="btn-outline sticky-batch-btn xs-pressable"
        data-testid="detail-add-batch-btn"
        @click="goAddBatch"
      >
        + 补录批次
      </button>
      <button
        class="btn-primary sticky-take-btn xs-pressable"
        :disabled="detail.available_qty <= 0"
        data-testid="detail-take-btn"
        @click="openTakeModal"
      >
        {{ detail.available_qty > 0 ? "用药登记 (FEFO)" : "暂无可用库存" }}
      </button>
    </view>

    <!-- 更多操作底部动作表 -->
    <view
      v-if="showMoreSheet && detail"
      class="sheet-mask xs-mask-in"
      @click="showMoreSheet = false"
    >
      <view class="more-sheet xs-pop-in" @click.stop>
        <view class="more-sheet-head">
          <text class="more-sheet-title">{{ detail.name }}</text>
          <text class="more-sheet-sub">药品档案管理操作</text>
        </view>

        <view
          class="more-sheet-item xs-pressable"
          data-testid="more-edit-btn"
          @click="goEditFromMore"
        >
          <text class="more-item-title">编辑药品档案</text>
          <text class="more-item-hint">修改药名、分类、人群或提醒线 ›</text>
        </view>

        <view
          class="more-sheet-item xs-pressable"
          data-testid="more-move-location-btn"
          @click="openMoveFromMore"
        >
          <text class="more-item-title">调整存放位置</text>
          <text class="more-item-hint">当前：{{ detail.location }} ›</text>
        </view>

        <view
          v-if="resolvedPhotoUrl"
          class="more-sheet-item xs-pressable"
          data-testid="more-clear-photo-btn"
          @click="clearPhotoFromMore"
        >
          <text class="more-item-title text-warn">移除实物对照照片</text>
          <text class="more-item-hint">同时清除照片上的标记</text>
        </view>

        <view
          class="more-sheet-item xs-pressable"
          data-testid="more-delete-btn"
          @click="deleteFromMore"
        >
          <text class="more-item-title text-danger">删除药品档案</text>
          <text class="more-item-hint">删除药品及所有批次（保留流水）</text>
        </view>

        <button class="btn-outline more-sheet-cancel" @click="showMoreSheet = false">
          取消
        </button>
      </view>
    </view>

    <!-- FEFO 取用弹窗 -->
    <view v-if="showTakeModal && detail" class="modal-mask xs-mask-in" @click="showTakeModal = false">
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">用药登记（FEFO 优先消耗快到期）</text>
        <text class="modal-desc">
          {{ detail.name }} · 可用余量：{{ formatQty(detail.available_qty) }} {{ detail.unit || "" }}
        </text>

        <view v-if="resolvedPhotoUrl" class="take-photo-ref">
          <text class="take-photo-tip">
            取药前请核对实物药盒与重点标记，防止拿错：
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
          <text class="field-label">本次用药人（选填 · 联动成员禁忌提示）</text>
          <view
            class="patient-picker-trigger xs-pressable"
            data-testid="take-patient-picker-btn"
            @click="showPatientPicker = true"
          >
            <text
              class="patient-picker-val"
              :class="{ 'is-empty': selectedPatientId === null }"
            >
              {{ takePatientDisplayText }}
            </text>
            <text class="patient-picker-arrow">选择 ›</text>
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
          <view class="stepper-row">
            <button class="step-btn" @click="adjustOpenShelfDays(-7)">-7</button>
            <button class="step-btn" @click="adjustOpenShelfDays(-1)">-</button>
            <input
              v-model="openForm.openShelfDays"
              class="step-input"
              type="number"
              placeholder="28"
            />
            <button class="step-btn" @click="adjustOpenShelfDays(1)">+</button>
            <button class="step-btn" @click="adjustOpenShelfDays(7)">+7</button>
          </view>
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

    <OptionPickerModal
      v-if="detail"
      v-model:visible="showMoveLocationModal"
      :model-value="detail.location"
      title="调整药品存放位置"
      subtitle="选择本家庭已有分区，或在下方输入新位置名称"
      layout="list"
      :options="moveLocationPickerOptions"
      empty-text="暂无其他已建位置，可在下方输入新存放位置"
      custom-placeholder="输入新的存放位置（如：玄关右侧抽屉）"
      :custom-hint-text="`参考写法：${LOCATION_HINT_EXAMPLES.join('、')}`"
      @update:model-value="submitMoveLocation"
    />

    <PatientPickerModal
      v-model:visible="showPatientPicker"
      v-model="selectedPatientId"
      :profiles="healthProfiles"
      title="选择本次用药人"
      subtitle="关联成员健康档案，自动检查药物过敏与人群禁忌"
    />
  </view>
</template>

<style scoped>
.detail-page {
  min-height: 100vh;
  background-color: var(--bg-page);
  padding: 14px 14px 104px;
}

.loading-box {
  padding: 40px 0;
  text-align: center;
}

.loading-text {
  font-size: 13px;
  color: var(--text-muted);
}

/* 深青质感顶部档案卡 */
.detail-hero {
  background: linear-gradient(145deg, #0D5E57 0%, #0A4641 55%, #083834 100%);
  border-radius: 16px;
  padding: 16px;
  margin-bottom: 12px;
  box-shadow: 0 8px 24px rgba(10, 70, 65, 0.22);
  color: #FFFFFF;
}

.hero-top {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 14px;
}

.hero-avatar-frame {
  padding: 2px;
  border-radius: 14px;
  background-color: rgba(255, 255, 255, 0.22);
  flex-shrink: 0;
}

.hero-title-col {
  flex: 1;
  min-width: 0;
}

.hero-name-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 7px;
}

.hero-med-name {
  font-size: 19px;
  font-weight: 800;
  color: #FFFFFF;
  line-height: 1.3;
  flex: 1;
  min-width: 0;
}

.hero-more-btn {
  width: 32px;
  height: 30px;
  border-radius: 9px;
  background-color: rgba(255, 255, 255, 0.16);
  border: 1px solid rgba(255, 255, 255, 0.22);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
}

.hero-more-dots {
  font-size: 18px;
  font-weight: 700;
  color: #FFFFFF;
  line-height: 1;
}

.hero-tag-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.hero-tag {
  font-size: 11px;
  font-weight: 600;
  color: #E6F7F4;
  background-color: rgba(255, 255, 255, 0.14);
  padding: 2px 8px;
  border-radius: 999px;
}

.hero-low-stock-pill {
  font-size: 11px;
  font-weight: 700;
  color: #FEF3C7;
  background-color: rgba(217, 119, 6, 0.55);
  border: 1px solid rgba(252, 211, 77, 0.45);
  padding: 2px 8px;
  border-radius: 999px;
}

.hero-metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 12px;
}

.hero-metric-cell {
  background-color: rgba(255, 255, 255, 0.11);
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 11px;
  padding: 9px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.hero-metric-label {
  font-size: 10px;
  color: rgba(230, 247, 244, 0.78);
}

.hero-metric-val {
  font-size: 16px;
  font-weight: 800;
  color: #FFFFFF;
  line-height: 1.25;
}

.hero-metric-val.tone-warn {
  color: #FDE68A;
}

.hero-metric-val.tone-danger {
  color: #FCA5A5;
}

.hero-metric-val.tone-muted {
  color: rgba(255, 255, 255, 0.72);
}

.hero-metric-unit {
  font-size: 11px;
  font-weight: 600;
  color: rgba(230, 247, 244, 0.85);
}

.hero-metric-sub {
  font-size: 10px;
  color: rgba(230, 247, 244, 0.74);
}

.hero-loc-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background-color: rgba(255, 255, 255, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.18);
  border-radius: 11px;
  padding: 8px 10px;
}

.hero-loc-scene {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}

.hero-loc-pin {
  font-size: 13px;
  font-weight: 700;
  color: #FFFFFF;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hero-loc-hint {
  font-size: 11px;
  font-weight: 600;
  color: #A7F3D0;
  flex-shrink: 0;
}

.hero-loc-move {
  padding: 4px 10px;
  border-radius: 999px;
  background-color: rgba(255, 255, 255, 0.94);
  flex-shrink: 0;
  cursor: pointer;
}

.hero-loc-move-text {
  font-size: 11px;
  font-weight: 800;
  color: #0A4641;
}

.hero-code-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 9px;
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.14);
}

.hero-code-item {
  font-size: 11px;
  color: rgba(230, 247, 244, 0.8);
}

/* 2 格 AI 智能辅助入口 */
.ai-tools-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}

.ai-tool-card {
  margin-bottom: 0;
  padding: 12px;
  border: 1px solid #CFE3DD;
  background: linear-gradient(180deg, #FFFFFF 0%, #F5FBF9 100%);
  display: flex;
  flex-direction: column;
  gap: 4px;
  cursor: pointer;
}

.ai-tool-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 2px;
}

.ai-tool-badge {
  font-size: 10px;
  font-weight: 700;
  color: #0F766E;
  background-color: #DDF3EE;
  padding: 2px 7px;
  border-radius: 999px;
}

.ai-tool-badge-alt {
  color: #1D4ED8;
  background-color: #E0EEFF;
}

.ai-tool-arrow {
  font-size: 14px;
  font-weight: 700;
  color: var(--color-primary);
}

.ai-tool-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.ai-tool-sub {
  font-size: 11px;
  color: var(--text-secondary);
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

/* 吸底固定主操作栏 */
.sticky-detail-bar {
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
  gap: 10px;
  box-shadow: 0 -4px 16px rgba(17, 24, 22, 0.08);
}

/* #ifdef H5 */
.sticky-detail-bar {
  left: 50%;
  right: auto;
  transform: translateX(-50%);
  width: 100%;
  max-width: var(--app-max-width, 100%);
}
/* #endif */

.sticky-batch-btn {
  flex: 1;
  height: 42px;
  line-height: 40px;
  font-size: 14px;
}

.sticky-take-btn {
  flex: 1.35;
  height: 42px;
  line-height: 42px;
  font-size: 14px;
}

/* 更多操作底部抽屉 */
.sheet-mask {
  position: fixed;
  inset: 0;
  z-index: 1100;
  background-color: rgba(17, 24, 22, 0.56);
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
}

.more-sheet {
  width: 100%;
  max-width: 540px;
  margin: 0 auto;
  background-color: #FFFFFF;
  border-radius: 18px 18px 0 0;
  padding: 16px 16px calc(18px + env(safe-area-inset-bottom));
  box-sizing: border-box;
  box-shadow: 0 -8px 28px rgba(17, 24, 22, 0.16);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.more-sheet-head {
  padding-bottom: 8px;
  border-bottom: 1px solid #E8F0ED;
}

.more-sheet-title {
  display: block;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.more-sheet-sub {
  display: block;
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}

.more-sheet-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 13px 12px;
  border-radius: 11px;
  background-color: #F7FAF9;
  border: 1px solid #E1ECE8;
  cursor: pointer;
}

.more-item-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.more-item-title.text-warn {
  color: #B45309;
}

.more-item-title.text-danger {
  color: var(--status-urgent);
}

.more-item-hint {
  font-size: 12px;
  color: var(--text-secondary);
}

.more-sheet-cancel {
  margin-top: 4px;
  height: 42px;
  line-height: 40px;
  font-size: 14px;
}

.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 1000;
  background-color: rgba(17, 24, 22, 0.52);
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

.patient-picker-trigger {
  height: 42px;
  background-color: #F7FAF9;
  border: 1px solid #DCE7E3;
  border-radius: 9px;
  padding: 0 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
}

.patient-picker-val {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.patient-picker-val.is-empty {
  color: var(--text-secondary);
  font-weight: 600;
}

.patient-picker-arrow {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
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
  gap: 6px;
}

.step-btn {
  margin: 0;
  min-width: 38px;
  width: 40px;
  height: 40px;
  line-height: 38px;
  background-color: #EEF3F1;
  color: var(--text-main);
  font-size: 15px;
  font-weight: 700;
  border-radius: 8px;
  padding: 0;
  flex-shrink: 0;
}

.step-input {
  flex: 1;
  min-width: 0;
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

/* 轻量化实物对照卡片 */
.photo-card {
  margin-bottom: 12px;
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

.photo-title-group {
  display: flex;
  align-items: center;
  gap: 6px;
}

.photo-card-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.photo-pin-count {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: #E7F5F2;
  padding: 2px 7px;
  border-radius: 999px;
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

.photo-empty-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 4px 2px;
  cursor: pointer;
}

.photo-empty-left {
  flex: 1;
  min-width: 0;
}

.photo-empty-title {
  display: block;
  font-size: 14px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.photo-empty-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.photo-empty-action {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  background-color: #EAF7F4;
  padding: 5px 10px;
  border-radius: 999px;
  flex-shrink: 0;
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
  z-index: 1200;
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

/* 关怀大字模式 */
.is-care-mode .hero-med-name,
.is-care-mode .hero-metric-val {
  font-size: 21px;
}

.is-care-mode .hero-metric-label,
.is-care-mode .leaflet-label,
.is-care-mode .section-sub,
.is-care-mode .ai-tool-sub {
  font-size: 13px;
}

.is-care-mode .leaflet-val,
.is-care-mode .ai-tool-title,
.is-care-mode .more-item-title,
.is-care-mode .modal-desc {
  font-size: 16px;
}

.is-care-mode .sticky-batch-btn,
.is-care-mode .sticky-take-btn {
  height: 48px;
  line-height: 46px;
  font-size: 16px;
}
</style>
