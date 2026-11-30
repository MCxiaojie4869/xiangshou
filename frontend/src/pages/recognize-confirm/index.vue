<script setup lang="ts">
import { computed, onUnmounted, reactive, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { addBatchApi } from "@/api/batch";
import { listLocationPhotosApi } from "@/api/family";
import {
  createMedicineApi,
  updateMedicinePhotoApi,
  uploadMedicinePhotoApi,
} from "@/api/medicine";
import { recognizeBoxApi } from "@/api/recognize";
import type {
  CatalogCandidateOut,
  ConfidenceLevel,
  LocationPhotoOut,
  PhotoAnnotationItem,
  TargetGroup,
} from "@/api/types";
import AiScanOverlay from "@/components/AiScanOverlay.vue";
import CandidateSelector from "@/components/CandidateSelector.vue";
import EmptyState from "@/components/EmptyState.vue";
import MedicinePhotoAnnotator from "@/components/MedicinePhotoAnnotator.vue";
import OptionPickerModal, {
  type PickerOptionItem,
} from "@/components/OptionPickerModal.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useRecognizeStore } from "@/stores/recognize";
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
const recognizeStore = useRecognizeStore();
const uiStore = useUiStore();

const ready = ref(false);
const showRawOcr = ref(false);
const submitting = ref(false);
const saveCoverPhoto = ref(true);
const coverPhotoIndex = ref(0);
const showPinAnnotator = ref(false);
const draftAnnotations = ref<PhotoAnnotationItem[]>([]);
const supplementOcrText = ref("");
const supplementing = ref(false);
const supElapsed = ref(0);
const supStage = ref(0);
const supPreview = ref("");

let supTimer: ReturnType<typeof setInterval> | null = null;
let supStage1: ReturnType<typeof setTimeout> | null = null;
let supStage2: ReturnType<typeof setTimeout> | null = null;

function clearSupplementTimers(): void {
  if (supTimer) {
    clearInterval(supTimer);
    supTimer = null;
  }
  if (supStage1) {
    clearTimeout(supStage1);
    supStage1 = null;
  }
  if (supStage2) {
    clearTimeout(supStage2);
    supStage2 = null;
  }
}

onUnmounted(() => {
  clearSupplementTimers();
});

const selectedCandidateId = ref<number | null>(null);
const matchedFamilyMedId = ref<number | null>(null);
const matchedFamilyLocation = ref<string | null>(null);
const appendToExisting = ref(false);

const locationPhotos = ref<LocationPhotoOut[]>([]);
const showCategoryPicker = ref(false);
const showLocationPicker = ref(false);
const showUnitPicker = ref(false);
const showMoreFields = ref(false);

const defaultPickerDate = addDaysIso(getTodayIso(), 180);

const form = reactive({
  name: "",
  barcode: "",
  approvalNumber: "",
  category: "感冒解热",
  location: "",
  targetGroup: "成人通用" as TargetGroup,
  minStock: "1",
  qty: "1",
  unit: "盒",
  expireDate: "",
  isOpened: false,
  openedAt: getTodayIso(),
  openShelfDays: "",
  note: "",
});

interface FieldMeta {
  confidence: ConfidenceLevel;
  verifiedByCatalog: boolean;
}

const fieldMeta = reactive<Record<string, FieldMeta>>({
  name: { confidence: "medium", verifiedByCatalog: false },
  barcode: { confidence: "medium", verifiedByCatalog: false },
  approvalNumber: { confidence: "medium", verifiedByCatalog: false },
  category: { confidence: "medium", verifiedByCatalog: false },
  targetGroup: { confidence: "medium", verifiedByCatalog: false },
  unit: { confidence: "medium", verifiedByCatalog: false },
});

const hasDraft = computed(
  () =>
    Boolean(recognizeStore.recognizeResult) ||
    Boolean(recognizeStore.barcodeResult),
);

const candidates = computed<CatalogCandidateOut[]>(() => {
  if (recognizeStore.recognizeResult) {
    return recognizeStore.recognizeResult.candidates || [];
  }
  if (recognizeStore.barcodeResult) {
    return recognizeStore.barcodeResult.candidates || [];
  }
  return [];
});

const warnings = computed<string[]>(() => {
  if (recognizeStore.recognizeResult) {
    return recognizeStore.recognizeResult.warnings || [];
  }
  if (recognizeStore.barcodeResult) {
    const src = recognizeStore.barcodeResult.source;
    if (src === "NOT_FOUND") {
      return ["未在本地标准库查到该 69 码，请手动核对药名与包装有效期"];
    }
    return ["69 码不含批号效期信息，请对照实拍药盒填写包装有效期"];
  }
  return [];
});

const previewPhotos = computed<string[]>(() => {
  if (recognizeStore.previewImages.length > 0) {
    return recognizeStore.previewImages;
  }
  return recognizeStore.previewImage ? [recognizeStore.previewImage] : [];
});

const realPreviewPhotos = computed<string[]>(() =>
  previewPhotos.value.filter(
    (src) => Boolean(src) && !src.startsWith("data:image/svg+xml"),
  ),
);

const selectedCoverPhoto = computed<string>(
  () =>
    realPreviewPhotos.value[coverPhotoIndex.value] ||
    realPreviewPhotos.value[0] ||
    "",
);

const hasMissingKeyFields = computed<boolean>(
  () =>
    !form.expireDate.trim() ||
    !form.barcode.trim() ||
    !form.approvalNumber.trim(),
);

const rawOcrText = computed(() => {
  const base = recognizeStore.recognizeResult?.raw_ocr_text || "";
  if (!supplementOcrText.value) return base;
  return base ? `${base}\n\n【补充实拍】\n${supplementOcrText.value}` : supplementOcrText.value;
});

const sourceBadgeText = computed(() => {
  if (recognizeStore.recognizeResult) {
    const modeMap: Record<string, string> = {
      mock: "AI 识别 · Mock 演示",
      single: "AI 识别 · 单模型",
      pipeline: "AI 识别 · 双模型流水线",
    };
    return modeMap[recognizeStore.recognizeResult.mode] || "AI 药盒识别";
  }
  if (recognizeStore.barcodeResult) {
    const srcMap: Record<string, string> = {
      FAMILY: "69码 · 家庭历史命中",
      CATALOG: "69码 · 本地标准库命中",
      API_CACHE: "69码 · 外部API缓存沉淀",
      NOT_FOUND: "69码 · 暂未收录",
    };
    return srcMap[recognizeStore.barcodeResult.source] || "69码查询";
  }
  return "";
});

const isValidExpireDate = computed(() =>
  /^20\d{2}-\d{2}-\d{2}$/.test(form.expireDate.trim()),
);

const previewEffectiveDate = computed(() => {
  if (!form.isOpened || !form.expireDate) return form.expireDate;
  return computePreviewEffectiveDate(
    form.expireDate,
    form.openedAt,
    Number(form.openShelfDays),
  );
});

const suggestedOpenShelfDays = computed(() => {
  const fromCandidate = candidates.value.find(
    (c) => c.id === selectedCandidateId.value,
  )?.default_open_shelf_days;
  if (fromCandidate) return fromCandidate;
  if (recognizeStore.recognizeResult?.fields.open_shelf_days.value) {
    return Number(recognizeStore.recognizeResult.fields.open_shelf_days.value);
  }
  if (recognizeStore.barcodeResult?.default_open_shelf_days) {
    return recognizeStore.barcodeResult.default_open_shelf_days;
  }
  return null;
});

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  ready.value = true;
  hydrateFromStore();
  if (!medicineStore.dashboard) {
    medicineStore.fetchDashboard().catch(() => undefined);
  }
  listLocationPhotosApi()
    .then((list) => {
      locationPhotos.value = list;
    })
    .catch(() => undefined);
});

const locationOptions = computed<string[]>(() => {
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const loc of [
    ...(medicineStore.dashboard?.locations || []),
    ...locationPhotos.value.map((p) => p.location_name),
    form.location,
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
  if (form.barcode.trim()) count += 1;
  if (form.approvalNumber.trim()) count += 1;
  if (form.note.trim()) count += 1;
  return count;
});

const confirmSummaryText = computed(() => {
  const act = appendToExisting.value && matchedFamilyMedId.value ? "追加批次" : "新建入库";
  const exp = form.expireDate.trim() || "待填效期";
  return `${act} · ${form.qty || "1"} ${form.unit || "盒"} · ${exp}`;
});

function adjustQty(delta: number): void {
  const cur = Number(form.qty) || 0;
  const next = Math.max(0.5, Math.round((cur + delta) * 100) / 100);
  form.qty = formatQty(next);
}

function hydrateFromStore(): void {
  saveCoverPhoto.value = true;
  coverPhotoIndex.value = 0;
  showPinAnnotator.value = false;
  draftAnnotations.value = [];

  if (recognizeStore.recognizeResult) {
    const res = recognizeStore.recognizeResult;
    const f = res.fields;

    form.name = String(f.name.value || "");
    form.barcode = String(f.barcode.value || "");
    form.approvalNumber = String(f.approval_number.value || "");
    form.category = String(f.category.value || "感冒解热");
    form.targetGroup = f.target_group.value || "成人通用";
    form.unit = String(f.unit.value || "盒");
    form.qty = String(f.qty.value || 1);
    form.expireDate = f.expire_date.value ? String(f.expire_date.value) : "";

    const shelf = f.open_shelf_days.value;
    form.openShelfDays = shelf ? String(shelf) : "";
    form.isOpened = false;
    form.openedAt = getTodayIso();

    matchedFamilyMedId.value = res.matched_family_medicine_id;
    matchedFamilyLocation.value = res.matched_family_location;
    appendToExisting.value = Boolean(res.matched_family_medicine_id);
    form.location = res.matched_family_location || "";
    if (res.matched_family_min_stock !== null && res.matched_family_min_stock !== undefined) {
      form.minStock = String(res.matched_family_min_stock);
    }

    fieldMeta.name = {
      confidence: f.name.confidence,
      verifiedByCatalog: f.name.verified_by_catalog,
    };
    fieldMeta.barcode = {
      confidence: f.barcode.confidence,
      verifiedByCatalog: f.barcode.verified_by_catalog,
    };
    fieldMeta.approvalNumber = {
      confidence: f.approval_number.confidence,
      verifiedByCatalog: f.approval_number.verified_by_catalog,
    };
    fieldMeta.category = {
      confidence: f.category.confidence,
      verifiedByCatalog: f.category.verified_by_catalog,
    };
    fieldMeta.targetGroup = {
      confidence: f.target_group.confidence,
      verifiedByCatalog: f.target_group.verified_by_catalog,
    };
    fieldMeta.unit = {
      confidence: f.unit.confidence,
      verifiedByCatalog: f.unit.verified_by_catalog,
    };

    selectedCandidateId.value =
      res.candidates.length > 0 && f.name.verified_by_catalog
        ? res.candidates[0].id
        : null;
    return;
  }

  if (recognizeStore.barcodeResult) {
    const b = recognizeStore.barcodeResult;
    form.barcode = b.barcode;
    form.name = b.name || "";
    form.approvalNumber = b.approval_number || "";
    form.category = b.category || "感冒解热";
    form.location = b.location || "";
    form.targetGroup = b.target_group || "成人通用";
    form.minStock = b.min_stock !== null && b.min_stock !== undefined ? String(b.min_stock) : "1";
    form.unit = b.default_unit || "盒";
    form.qty = "1";
    form.expireDate = "";
    form.openShelfDays = b.default_open_shelf_days
      ? String(b.default_open_shelf_days)
      : "";
    form.isOpened = false;
    form.openedAt = getTodayIso();

    matchedFamilyMedId.value = b.matched_medicine_id;
    matchedFamilyLocation.value = b.location;
    appendToExisting.value = Boolean(b.matched_medicine_id);
    saveCoverPhoto.value = !Boolean(b.matched_medicine_id);

    const verified = b.found && b.source !== "NOT_FOUND";
    const conf: ConfidenceLevel = verified ? "high" : "low";
    for (const key of Object.keys(fieldMeta)) {
      fieldMeta[key] = { confidence: conf, verifiedByCatalog: verified };
    }
    selectedCandidateId.value =
      b.candidates.length > 0 ? b.candidates[0].id : null;
  }
}

function applyCandidate(candidate: CatalogCandidateOut): void {
  selectedCandidateId.value = candidate.id;
  form.name = candidate.name;
  form.category = candidate.category;
  form.targetGroup = candidate.target_group;
  form.unit = candidate.default_unit;
  if (candidate.barcode) {
    form.barcode = candidate.barcode;
  }
  if (candidate.approval_number) {
    form.approvalNumber = candidate.approval_number;
  }
  if (candidate.default_open_shelf_days) {
    form.openShelfDays = String(candidate.default_open_shelf_days);
  }
  for (const key of Object.keys(fieldMeta)) {
    fieldMeta[key] = { confidence: "high", verifiedByCatalog: true };
  }
  uni.showToast({ title: `已套用「${candidate.name}」`, icon: "none" });
}

function getFieldBadge(key: string): { text: string; cls: string } {
  const meta = fieldMeta[key];
  if (!meta) return { text: "请核对", cls: "badge-amber" };
  if (meta.verifiedByCatalog) {
    return { text: "标准库已校验", cls: "badge-green" };
  }
  if (meta.confidence === "low") {
    return { text: "请手动核对", cls: "badge-red" };
  }
  return { text: "请核对", cls: "badge-amber" };
}

function getFieldBorderClass(key: string): string {
  const meta = fieldMeta[key];
  if (!meta || meta.verifiedByCatalog) return "";
  return meta.confidence === "low" ? "input-red" : "input-amber";
}

function onExpireDateChange(e: { detail: { value: string } }): void {
  form.expireDate = e.detail.value;
}

function onOpenedDateChange(e: { detail: { value: string } }): void {
  form.openedAt = e.detail.value;
}

function toggleOpened(): void {
  form.isOpened = !form.isOpened;
  if (form.isOpened && !form.openShelfDays) {
    form.openShelfDays = suggestedOpenShelfDays.value
      ? String(suggestedOpenShelfDays.value)
      : "28";
  }
}

function previewPhotoAt(idx = 0): void {
  if (previewPhotos.value.length === 0) return;
  uni.previewImage({
    urls: previewPhotos.value,
    current: previewPhotos.value[idx] || previewPhotos.value[0],
  });
}

function startSupplementOverlay(preview: string): void {
  clearSupplementTimers();
  supPreview.value = preview;
  supElapsed.value = 0;
  supStage.value = 0;
  supplementing.value = true;
  supTimer = setInterval(() => {
    supElapsed.value += 1;
  }, 1000);
  supStage1 = setTimeout(() => {
    if (supplementing.value) supStage.value = 1;
  }, 1400);
  supStage2 = setTimeout(() => {
    if (supplementing.value) supStage.value = 2;
  }, 3200);
}

function handleSupplementPhoto(): void {
  if (supplementing.value) return;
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
        const compressed = await compressImageToBase64(path, 1280, 0.8);
        let previewUrl = compressed;
        /* #ifndef H5 */
        previewUrl = path;
        /* #endif */
        startSupplementOverlay(previewUrl);
        const supRes = await recognizeBoxApi({
          images_base64: [compressed],
        });
        const f = supRes.fields;
        const filled: string[] = [];

        if (!form.expireDate.trim() && f.expire_date.value) {
          form.expireDate = String(f.expire_date.value);
          filled.push("包装有效期");
        }
        if (!form.barcode.trim() && f.barcode.value) {
          form.barcode = String(f.barcode.value);
          fieldMeta.barcode = {
            confidence: f.barcode.confidence,
            verifiedByCatalog: f.barcode.verified_by_catalog,
          };
          filled.push("69条形码");
        }
        if (!form.approvalNumber.trim() && f.approval_number.value) {
          form.approvalNumber = String(f.approval_number.value);
          fieldMeta.approvalNumber = {
            confidence: f.approval_number.confidence,
            verifiedByCatalog: f.approval_number.verified_by_catalog,
          };
          filled.push("国药准字");
        }
        if (
          (!form.name.trim() ||
            (fieldMeta.name.confidence === "low" &&
              !fieldMeta.name.verifiedByCatalog)) &&
          f.name.value
        ) {
          form.name = String(f.name.value);
          fieldMeta.name = {
            confidence: f.name.confidence,
            verifiedByCatalog: f.name.verified_by_catalog,
          };
          if (f.category.value) form.category = String(f.category.value);
          if (f.target_group.value) form.targetGroup = f.target_group.value;
          if (f.unit.value) form.unit = String(f.unit.value);
          filled.push("药品名称");
        }
        if (!form.openShelfDays.trim() && f.open_shelf_days.value) {
          form.openShelfDays = String(f.open_shelf_days.value);
          filled.push("开封效期");
        }
        if (!matchedFamilyMedId.value && supRes.matched_family_medicine_id) {
          matchedFamilyMedId.value = supRes.matched_family_medicine_id;
          matchedFamilyLocation.value = supRes.matched_family_location;
          appendToExisting.value = true;
          if (supRes.matched_family_location) {
            form.location = supRes.matched_family_location;
          }
        }

        recognizeStore.appendPreviewImage(previewUrl);
        if (supRes.raw_ocr_text) {
          supplementOcrText.value = supplementOcrText.value
            ? `${supplementOcrText.value}\n${supRes.raw_ocr_text}`
            : supRes.raw_ocr_text;
        }
        uni.showToast({
          title:
            filled.length > 0
              ? `已自动补全：${filled.join("、")}`
              : "已完成补拍，已同步保存实拍图供对照",
          icon: "none",
          duration: 2400,
        });
      } catch {
        // toast handled by request wrapper or catch
      } finally {
        clearSupplementTimers();
        supplementing.value = false;
      }
    },
  });
}

function goHome(): void {
  uni.reLaunch({ url: "/pages/home/index" });
}

async function handleConfirmSubmit(): Promise<void> {
  if (!form.name.trim()) {
    uni.showToast({ title: "请填写药品名称", icon: "none" });
    return;
  }
  const qty = Number(form.qty);
  if (!Number.isFinite(qty) || qty <= 0) {
    uni.showToast({ title: "入库数量必须大于 0", icon: "none" });
    return;
  }
  if (!form.unit.trim()) {
    uni.showToast({ title: "请填写库存单位", icon: "none" });
    return;
  }
  if (!isValidExpireDate.value) {
    uni.showToast({
      title: "请核对并填写包装有效期（YYYY-MM-DD）",
      icon: "none",
      duration: 2600,
    });
    return;
  }
  if (form.isOpened) {
    const shelfDays = Math.floor(Number(form.openShelfDays));
    if (!Number.isFinite(shelfDays) || shelfDays <= 0) {
      uni.showToast({ title: "开封后有效天数必须大于 0", icon: "none" });
      return;
    }
  }
  if ((!appendToExisting.value || !matchedFamilyMedId.value) && !form.location.trim()) {
    uni.showToast({ title: "请填写或选择存放位置", icon: "none" });
    showLocationPicker.value = true;
    return;
  }

  submitting.value = true;
  try {
    let uploadedPhotoUrl: string | null = null;
    if (saveCoverPhoto.value && selectedCoverPhoto.value) {
      const compactCover = await compressImageToBase64(
        selectedCoverPhoto.value,
        800,
        0.78,
      );
      const upRes = await uploadMedicinePhotoApi(compactCover);
      uploadedPhotoUrl = upRes.image_url;
    }

    let targetMedId = matchedFamilyMedId.value;
    const batchPayload = {
      qty,
      unit: form.unit.trim(),
      expire_date: form.expireDate.trim(),
      opened_at: form.isOpened ? form.openedAt : null,
      open_shelf_days: form.isOpened
        ? Math.floor(Number(form.openShelfDays))
        : null,
      note:
        form.note.trim() ||
        (recognizeStore.sourceType === "photo" ? "AI 识药盒核对入库" : "69 码扫码核对入库"),
    };

    if (appendToExisting.value && targetMedId) {
      await addBatchApi(targetMedId, batchPayload);
      if (uploadedPhotoUrl) {
        await updateMedicinePhotoApi(targetMedId, {
          image_url: uploadedPhotoUrl,
          photo_annotations: draftAnnotations.value,
        });
      }
    } else {
      const created = await createMedicineApi({
        name: form.name.trim(),
        barcode: form.barcode.trim() || null,
        approval_number: form.approvalNumber.trim() || null,
        category: form.category.trim() || "感冒解热",
        location: form.location.trim(),
        target_group: form.targetGroup,
        min_stock: Math.max(0, Math.floor(Number(form.minStock) || 1)),
        image_url: uploadedPhotoUrl,
        photo_annotations: uploadedPhotoUrl ? draftAnnotations.value : [],
        initial_batch: batchPayload,
      });
      targetMedId = created.id;
    }

    recognizeStore.clear();
    uni.showToast({ title: "核对入库成功", icon: "success" });
    setTimeout(() => {
      uni.redirectTo({
        url: `/pages/medicine-detail/index?id=${targetMedId}`,
      });
    }, 200);
  } catch {
    // handled by request wrapper
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <view
    v-if="ready"
    class="confirm-page"
    :class="{ 'is-care-mode': uiStore.careMode }"
  >
    <EmptyState
      v-if="!hasDraft"
      title="暂无待核对识别记录"
      description="请先从药箱首页通过「拍照识药盒」或「扫码录入」发起识别"
      action-text="返回药箱首页"
      @action="goHome"
    />

    <template v-else>
      <!-- 顶部实拍对照图与识别来源 -->
      <view class="card ref-card">
        <view class="ref-header">
          <text class="ref-title">实拍对照与识别摘要</text>
          <text class="source-pill">{{ sourceBadgeText }}</text>
        </view>

        <view
          v-if="previewPhotos.length === 1"
          class="thumb-box"
          @click="previewPhotoAt(0)"
        >
          <image
            :src="previewPhotos[0]"
            mode="aspectFit"
            class="preview-thumb"
          />
          <text class="thumb-hint">点击放大对照原药盒</text>
        </view>

        <view v-else-if="previewPhotos.length > 1" class="multi-thumb-strip">
          <view
            v-for="(src, idx) in previewPhotos"
            :key="idx"
            class="multi-thumb-card xs-pressable"
            @click="previewPhotoAt(idx)"
          >
            <image
              :src="src"
              mode="aspectFill"
              class="multi-thumb-img"
            />
            <text class="multi-thumb-tag">图 {{ idx + 1 }}</text>
          </view>
        </view>

        <view v-if="warnings.length > 0" class="warning-box">
          <text v-for="(w, idx) in warnings" :key="idx" class="warning-line">
            • {{ w }}
          </text>
        </view>

        <view class="supplement-row">
          <text v-if="hasMissingKeyFields" class="supplement-tip">
            缺效期或条码？可原地补拍药盒另一面
          </text>
          <button
            class="btn-outline supplement-btn xs-pressable"
            :disabled="supplementing"
            @click="handleSupplementPhoto"
          >
            + 补拍药盒另一面（补全空缺字段）
          </button>
        </view>

        <view v-if="rawOcrText" class="ocr-wrap">
          <text class="ocr-toggle" @click="showRawOcr = !showRawOcr">
            {{ showRawOcr ? "收起药盒 OCR 原始文字 ▲" : "展开查看药盒 OCR 原始文字 ▼" }}
          </text>
          <text v-if="showRawOcr" class="ocr-text">{{ rawOcrText }}</text>
        </view>

        <!-- 实物图沉淀与提前打标 -->
        <view v-if="realPreviewPhotos.length > 0" class="cover-pin-box">
          <view class="cover-toggle-row" @click="saveCoverPhoto = !saveCoverPhoto">
            <view class="cover-toggle-info">
              <text class="cover-toggle-title">保存实拍图为药品实物照</text>
              <text class="cover-toggle-sub">取药打卡时可直接对照确认，防止拿错</text>
            </view>
            <view class="switch-track" :class="{ 'is-on': saveCoverPhoto }">
              <view class="switch-thumb" />
            </view>
          </view>

          <view
            v-if="saveCoverPhoto && realPreviewPhotos.length > 1"
            class="cover-pick-row"
          >
            <text class="cover-pick-label">选用封面：</text>
            <text
              v-for="(p, idx) in realPreviewPhotos"
              :key="idx"
              class="select-chip"
              :class="{ 'is-active': coverPhotoIndex === idx }"
              @click="coverPhotoIndex = idx"
            >
              图 {{ idx + 1 }}
            </text>
          </view>

          <view v-if="saveCoverPhoto && selectedCoverPhoto" class="cover-pin-wrap">
            <button
              class="btn-outline pin-expand-btn xs-pressable"
              @click="showPinAnnotator = !showPinAnnotator"
            >
              {{
                showPinAnnotator
                  ? `收起图上打标（已标 ${draftAnnotations.length} 个）`
                  : draftAnnotations.length > 0
                    ? `📌 编辑图上标记（已标 ${draftAnnotations.length} 个）`
                    : "📌 在图上提前打标记（可选）"
              }}
            </button>
            <MedicinePhotoAnnotator
              v-if="showPinAnnotator"
              :image-url="selectedCoverPhoto"
              :annotations="draftAnnotations"
              :editable="true"
              :show-zoom="false"
              @update:annotations="draftAnnotations = $event"
            />
          </view>
        </view>
      </view>

      <!-- 家庭历史命中提示 -->
      <view v-if="matchedFamilyMedId" class="card family-hit-card">
        <text class="family-hit-title">
          家庭药箱已存在「{{ form.name }}」（位置：{{ matchedFamilyLocation }}）
        </text>
        <view class="mode-switch-row">
          <text
            class="mode-chip"
            :class="{ 'is-active': appendToExisting }"
            @click="appendToExisting = true"
          >
            直接追加新批次（推荐）
          </text>
          <text
            class="mode-chip"
            :class="{ 'is-active': !appendToExisting }"
            @click="appendToExisting = false"
          >
            作为新药品建档
          </text>
        </view>
      </view>

      <!-- Top-3 标准库候选词条 -->
      <CandidateSelector
        :candidates="candidates"
        :selected-id="selectedCandidateId"
        @select="applyCandidate"
      />

      <!-- 核对表单 -->
      <view class="card form-card">
        <text class="section-title">人工核对与补全信息</text>

        <!-- 药品名称 -->
        <view class="field-group">
          <view class="label-row">
            <text class="field-label">药品通用名 *</text>
            <text class="conf-tag" :class="getFieldBadge('name').cls">
              {{ getFieldBadge("name").text }}
            </text>
          </view>
          <input
            v-model="form.name"
            class="field-input"
            :class="getFieldBorderClass('name')"
            type="text"
            placeholder="请核对或填写标准药名"
          />
        </view>

        <!-- 动态包装有效期（强制核对，缺失标红，已填标黄） -->
        <view
          class="expiry-highlight-box"
          :class="isValidExpireDate ? 'expiry-amber' : 'expiry-red'"
        >
          <view class="label-row">
            <text class="field-label">包装有效期至 (YYYY-MM-DD) *</text>
            <text
              class="conf-tag"
              :class="isValidExpireDate ? 'badge-amber' : 'badge-red'"
            >
              {{ isValidExpireDate ? "动态效期 · 请对照药盒核对" : "未识别有效期，请手动填写" }}
            </text>
          </view>

          <view class="expiry-input-row">
            <input
              v-model="form.expireDate"
              class="expiry-text-input"
              type="text"
              placeholder="请输入 YYYY-MM-DD（如 2027-08-15）"
            />
            <picker
              mode="date"
              :value="form.expireDate || defaultPickerDate"
              @change="onExpireDateChange"
            >
              <view class="picker-trigger">
                <text class="picker-trigger-text">日历选择</text>
              </view>
            </picker>
          </view>
        </view>

        <!-- 数量步进器与单位选择 -->
        <view class="row-2">
          <view class="field-group" style="flex: 1.35">
            <view class="label-row">
              <text class="field-label">入库数量 *</text>
            </view>
            <view class="stepper-ctrl">
              <view class="step-btn" @click="adjustQty(-1)">
                <text class="step-btn-text">-</text>
              </view>
              <input
                v-model="form.qty"
                class="step-input"
                type="digit"
                placeholder="1"
              />
              <view class="step-btn" @click="adjustQty(1)">
                <text class="step-btn-text">+</text>
              </view>
            </view>
          </view>
          <view class="field-group flex-1">
            <view class="label-row">
              <text class="field-label">单位 *</text>
              <text class="conf-tag" :class="getFieldBadge('unit').cls">
                {{ getFieldBadge("unit").text }}
              </text>
            </view>
            <view
              class="unit-trigger xs-pressable"
              :class="getFieldBorderClass('unit')"
              data-testid="confirm-unit-picker"
              @click="showUnitPicker = true"
            >
              <text class="unit-trigger-val">{{ form.unit || "盒" }}</text>
              <text class="unit-trigger-arrow">▾</text>
            </view>
          </view>
        </view>

        <!-- 开封效期折算（滑动开关） -->
        <view class="opened-toggle-row" @click="toggleOpened">
          <view class="toggle-text-col">
            <text class="toggle-title">是否已开封使用</text>
            <text class="toggle-sub">
              {{
                suggestedOpenShelfDays
                  ? `标准库建议：该药开封后有效 ${suggestedOpenShelfDays} 天`
                  : "滴眼液、糖浆等开封后请勾选折算效期"
              }}
            </text>
          </view>
          <view class="switch-track" :class="{ 'is-on': form.isOpened }">
            <view class="switch-thumb" />
          </view>
        </view>

        <view v-if="form.isOpened" class="opened-panel">
          <view class="field-group">
            <text class="field-label">首次开封日期</text>
            <picker mode="date" :value="form.openedAt" @change="onOpenedDateChange">
              <view class="picker-box">
                <text class="picker-val">{{ form.openedAt }}</text>
                <text class="picker-hint">点击修改</text>
              </view>
            </picker>
          </view>

          <view class="field-group">
            <text class="field-label">开封后有效天数</text>
            <input
              v-model="form.openShelfDays"
              class="field-input"
              type="number"
              placeholder="如 28"
            />
            <view class="chip-grid">
              <text
                v-for="preset in OPEN_SHELF_PRESETS"
                :key="preset.label"
                class="select-chip"
                :class="{ 'is-active': Number(form.openShelfDays) === preset.days }"
                @click="form.openShelfDays = String(preset.days)"
              >
                {{ preset.label }}
              </text>
            </view>
          </view>

          <text v-if="previewEffectiveDate" class="preview-line">
            折算后有效截止日：{{ previewEffectiveDate }}
          </text>
        </view>

        <!-- 新建药品档案字段（统一使用单行选择弹窗 + 三段式人群控件） -->
        <template v-if="!appendToExisting || !matchedFamilyMedId">
          <view
            class="picker-row-card xs-pressable"
            :class="getFieldBorderClass('category')"
            data-testid="confirm-category-picker"
            @click="showCategoryPicker = true"
          >
            <view class="picker-row-left">
              <view class="label-row">
                <text class="picker-row-label">症状分类 *</text>
                <text class="conf-tag" :class="getFieldBadge('category').cls">
                  {{ getFieldBadge("category").text }}
                </text>
              </view>
              <view class="picker-val-wrap">
                <image
                  :src="getCategoryIcon(form.category)"
                  mode="aspectFit"
                  class="picker-cat-icon"
                />
                <text class="picker-row-val">{{ form.category }}</text>
              </view>
            </view>
            <text class="picker-row-arrow">选择 ›</text>
          </view>

          <view
            class="picker-row-card xs-pressable"
            data-testid="confirm-location-picker"
            @click="showLocationPicker = true"
          >
            <view class="picker-row-left">
              <text class="picker-row-label">药箱存放位置 *</text>
              <view class="picker-val-wrap">
                <text v-if="form.location.trim()" class="picker-row-val">
                  📍 {{ form.location }}
                </text>
                <text v-else class="picker-row-placeholder">
                  请添加或选择存放位置
                </text>
                <text
                  v-if="form.location.trim() && hasPhotoForLocation(form.location)"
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

          <view class="field-group">
            <view class="label-row">
              <text class="field-label">适用人群 *</text>
              <text class="conf-tag" :class="getFieldBadge('targetGroup').cls">
                {{ getFieldBadge("targetGroup").text }}
              </text>
            </view>
            <view class="seg-track">
              <view
                v-for="tg in TARGET_GROUPS"
                :key="tg"
                class="seg-item"
                :class="{ 'is-active': form.targetGroup === tg }"
                @click="form.targetGroup = tg"
              >
                <text class="seg-text">{{ tg }}</text>
              </view>
            </view>
          </view>
        </template>

        <!-- 可折叠专业信息抽屉（69条码 / 国药准字 / 入库备注） -->
        <view class="more-drawer">
          <view
            class="more-head"
            data-testid="confirm-more-toggle"
            @click="showMoreFields = !showMoreFields"
          >
            <view class="more-head-left">
              <text class="more-title">更多专业信息（69码 / 准字 / 备注）</text>
              <text v-if="filledMoreFieldsCount > 0" class="more-badge">
                已识别 {{ filledMoreFieldsCount }} 项
              </text>
            </view>
            <text class="more-link">
              {{ showMoreFields ? "收起 ▴" : "核对/修改 ▾" }}
            </text>
          </view>

          <text
            v-if="!showMoreFields"
            class="more-preview"
            @click="showMoreFields = true"
          >
            {{
              [
                form.barcode ? `条码 ${form.barcode}` : '',
                form.approvalNumber || '',
                form.note ? '含备注' : '',
              ]
                .filter(Boolean)
                .join(' · ') || '暂无已识别的条码或准字（点击可手动补充）'
            }}
          </text>

          <view v-if="showMoreFields" class="more-body">
            <view class="row-2">
              <view class="field-group flex-1">
                <view class="label-row">
                  <text class="field-label">69 条码</text>
                  <text class="conf-tag" :class="getFieldBadge('barcode').cls">
                    {{ getFieldBadge("barcode").text }}
                  </text>
                </view>
                <input v-model="form.barcode" class="field-input" type="text" placeholder="选填" />
              </view>
              <view class="field-group flex-1">
                <view class="label-row">
                  <text class="field-label">国药准字</text>
                  <text class="conf-tag" :class="getFieldBadge('approvalNumber').cls">
                    {{ getFieldBadge("approvalNumber").text }}
                  </text>
                </view>
                <input v-model="form.approvalNumber" class="field-input" type="text" placeholder="选填" />
              </view>
            </view>

            <view class="field-group">
              <text class="field-label">入库备注（选填）</text>
              <input
                v-model="form.note"
                class="field-input"
                type="text"
                placeholder="如：核对实拍药盒后入库"
              />
            </view>
          </view>
        </view>
      </view>

      <!-- 强制人工核对确认提交栏 -->
      <view class="confirm-footer">
        <text class="confirm-footer-summary">{{ confirmSummaryText }}</text>
        <button
          class="btn-primary confirm-submit-btn xs-pressable"
          :disabled="submitting"
          @click="handleConfirmSubmit"
        >
          {{ submitting ? "提交中..." : "核对无误，确认入库" }}
        </button>
      </view>
    </template>

    <OptionPickerModal
      v-model:visible="showCategoryPicker"
      v-model="form.category"
      title="选择症状分类"
      subtitle="选规范居家分类，或在下方自定义（自定义自动使用「其他」图标）"
      layout="grid"
      :options="categoryPickerOptions"
      custom-placeholder="输入自定义症状分类（自动配「其他」图标）"
    />

    <OptionPickerModal
      v-model:visible="showLocationPicker"
      v-model="form.location"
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
      v-model="form.unit"
      title="选择库存单位"
      layout="grid"
      :options="unitPickerOptions"
      custom-placeholder="输入自定义单位..."
    />

    <AiScanOverlay
      :visible="supplementing"
      :preview-image="supPreview"
      :image-count="1"
      title="AI 正在补拍识别空缺信息…"
      :elapsed-seconds="supElapsed"
      :active-stage="supStage"
    />
  </view>
</template>

<style scoped>
.confirm-page {
  min-height: 100vh;
  background-color: var(--bg-page);
  padding: 14px 14px 90px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.ref-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.ref-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.ref-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.source-pill {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 3px 9px;
  border-radius: 999px;
}

.thumb-box {
  background-color: #F8FAF9;
  border: 1px solid var(--border-line);
  border-radius: 10px;
  padding: 8px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}

.preview-thumb {
  width: 100%;
  height: 150px;
  border-radius: 8px;
}

.thumb-hint {
  font-size: 11px;
  color: var(--text-muted);
}

.warning-box {
  background-color: #FEF7E6;
  border: 1px solid #F3D19E;
  border-radius: 8px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.warning-line {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-warning);
}

.ocr-wrap {
  border-top: 1px solid #EEF3F1;
  padding-top: 8px;
}

.ocr-toggle {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  cursor: pointer;
}

.ocr-text {
  display: block;
  margin-top: 6px;
  padding: 8px 10px;
  background-color: #F6F8F7;
  border-radius: 8px;
  font-size: 12px;
  color: var(--text-secondary);
  white-space: pre-wrap;
}

.family-hit-card {
  background-color: #EBF7F5;
  border-color: #A9D6CF;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.family-hit-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.mode-switch-row {
  display: flex;
  gap: 8px;
}

.mode-chip {
  flex: 1;
  text-align: center;
  padding: 6px 8px;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 600;
  background-color: #FFFFFF;
  color: var(--text-secondary);
  border: 1px solid var(--border-line);
}

.mode-chip.is-active {
  background-color: var(--color-primary);
  color: #FFFFFF;
  border-color: var(--color-primary);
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

.field-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.field-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.conf-tag {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
}

.badge-green {
  color: var(--status-safe);
  background-color: var(--status-safe-bg);
}

.badge-amber {
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
}

.badge-red {
  color: var(--status-urgent);
  background-color: var(--status-urgent-bg);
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

.input-amber {
  border-color: var(--status-warning);
  background-color: #FFFDF7;
}

.input-red {
  border-color: var(--status-urgent);
  background-color: #FFF8F8;
}

.expiry-highlight-box {
  border-radius: 10px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.expiry-amber {
  border: 1.5px solid var(--status-warning);
  background-color: #FFFBEB;
}

.expiry-red {
  border: 1.5px solid var(--status-urgent);
  background-color: #FEF2F2;
}

.expiry-input-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.expiry-text-input {
  flex: 1;
  height: 38px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 10px;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.picker-trigger {
  height: 38px;
  padding: 0 12px;
  border-radius: 8px;
  background-color: #FFFFFF;
  border: 1px solid var(--color-primary);
  display: flex;
  align-items: center;
  justify-content: center;
}

.picker-trigger-text {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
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
  color: var(--status-warning);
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

.picker-box {
  height: 38px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 8px;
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

.preview-line {
  font-size: 13px;
  font-weight: 700;
  color: var(--status-warning);
}

.confirm-footer {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 50;
  padding: 10px 14px calc(10px + env(safe-area-inset-bottom));
  background-color: #FFFFFF;
  border-top: 1px solid var(--border-line);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  box-shadow: 0 -4px 16px rgba(17, 24, 22, 0.08);
}

/* #ifdef H5 */
.confirm-footer {
  left: 50%;
  right: auto;
  transform: translateX(-50%);
  width: 100%;
  max-width: var(--app-max-width, 100%);
}
/* #endif */

.confirm-footer-summary {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.confirm-submit-btn {
  height: 40px;
  line-height: 40px;
  font-size: 14px;
  padding: 0 18px;
  flex-shrink: 0;
}

.toggle-text-col {
  flex: 1;
  min-width: 0;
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

.stepper-ctrl {
  display: flex;
  align-items: center;
  gap: 6px;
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
  flex: 1;
  min-width: 0;
  height: 36px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  text-align: center;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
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
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
}

.picker-val-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 3px;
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

.more-drawer {
  border-top: 1px solid #E9F0ED;
  padding-top: 10px;
  display: flex;
  flex-direction: column;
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
  gap: 6px;
  flex: 1;
  min-width: 0;
}

.more-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.more-badge {
  font-size: 10px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 1px 6px;
  border-radius: 999px;
  flex-shrink: 0;
}

.more-link {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.more-preview {
  font-size: 12px;
  color: var(--text-muted);
  cursor: pointer;
}

.more-body {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.multi-thumb-strip {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.multi-thumb-card {
  position: relative;
  height: 94px;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid var(--border-line);
  background-color: #F4F9F8;
  cursor: pointer;
}

.multi-thumb-img {
  width: 100%;
  height: 100%;
  display: block;
}

.multi-thumb-tag {
  position: absolute;
  left: 5px;
  bottom: 5px;
  font-size: 10px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: rgba(17, 24, 22, 0.65);
  padding: 1px 6px;
  border-radius: 999px;
}

.supplement-row {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.supplement-tip {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-warning);
}

.supplement-btn {
  width: 100%;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
}

.is-care-mode .ref-title,
.is-care-mode .family-hit-title {
  font-size: 17px;
}

.is-care-mode .field-label,
.is-care-mode .warning-line,
.is-care-mode .supplement-tip,
.is-care-mode .supplement-btn {
  font-size: 14px;
}

.is-care-mode .confirm-submit-btn {
  height: 48px;
  line-height: 48px;
  font-size: 17px;
}

.cover-pin-box {
  border-top: 1px solid #EEF3F1;
  padding-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cover-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  background-color: #F4FAF8;
  border: 1px solid #D3EAE4;
  border-radius: 10px;
  padding: 9px 11px;
  cursor: pointer;
}

.cover-toggle-info {
  flex: 1;
  min-width: 0;
}

.cover-toggle-title {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.cover-toggle-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
}

.cover-pick-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.cover-pick-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.cover-pin-wrap {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.pin-expand-btn {
  width: 100%;
  height: 36px;
  line-height: 34px;
  font-size: 12px;
}
</style>
