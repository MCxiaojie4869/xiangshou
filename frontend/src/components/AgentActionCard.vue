<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { aiAgentExecuteApi } from "@/api/ai";
import type {
  AiAgentExecuteResponse,
  AiAgentPendingAction,
  HealthProfileOut,
  LocationPhotoOut,
  TargetGroup,
} from "@/api/types";
import OptionPickerModal, {
  type PickerOptionItem,
} from "@/components/OptionPickerModal.vue";
import PatientPickerModal from "@/components/PatientPickerModal.vue";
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
import { getCategoryIcon } from "@/utils/safetyGuides";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const props = withDefaults(
  defineProps<{
    action: AiAgentPendingAction;
    familyLocations: string[];
    locationPhotos?: LocationPhotoOut[];
    healthProfiles?: HealthProfileOut[];
    attachedPhotoBase64?: string | null;
    attachedPhotos?: string[];
  }>(),
  {
    locationPhotos: () => [],
    healthProfiles: () => [],
    attachedPhotoBase64: null,
    attachedPhotos: () => [],
  },
);

const emit = defineEmits<{
  executed: [res: AiAgentExecuteResponse];
}>();

const cardStatus = ref<"pending" | "executing" | "executed" | "dismissed">(
  "pending",
);
const executedResult = ref<AiAgentExecuteResponse | null>(null);

const showCategoryPicker = ref(false);
const showLocationPicker = ref(false);
const showUnitPicker = ref(false);
const showPatientPicker = ref(false);

const defaultPickerDate = addDaysIso(getTodayIso(), 180);

const p = props.action.payload || {};

const resolvedAttachedPhotos = computed<string[]>(() => {
  if (props.attachedPhotos && props.attachedPhotos.length > 0) {
    return props.attachedPhotos.filter((item) => Boolean(item && item.trim()));
  }
  return props.attachedPhotoBase64 ? [props.attachedPhotoBase64] : [];
});

const initialPhotoIdx = (() => {
  const list = resolvedAttachedPhotos.value;
  if (list.length === 0) return 0;
  const raw = Number(p.photo_index || 1);
  if (!Number.isFinite(raw) || raw < 1) return 0;
  return Math.min(list.length - 1, Math.floor(raw) - 1);
})();

const selectedPhotoIdx = ref<number>(initialPhotoIdx);

const selectedCoverPhoto = computed<string>(
  () =>
    resolvedAttachedPhotos.value[selectedPhotoIdx.value] ||
    resolvedAttachedPhotos.value[0] ||
    "",
);

const draft = reactive({
  // add_medicine_or_batch
  mode: String(p.mode || "create_medicine"),
  matched_medicine_id: p.matched_medicine_id ? Number(p.matched_medicine_id) : null,
  matched_medicine_name: String(p.matched_medicine_name || ""),
  name: String(p.name || ""),
  category: String(p.category || "其他常备"),
  location: String(p.location || ""),
  target_group: (TARGET_GROUPS.includes(p.target_group as TargetGroup)
    ? p.target_group
    : "成人通用") as TargetGroup,
  qty: String(p.qty ?? 1),
  unit: String(p.unit || "盒"),
  expire_date: String(p.expire_date || ""),
  min_stock: String(p.min_stock ?? 1),
  is_opened: Boolean(p.is_opened ?? false),
  opened_at: String(p.opened_at || getTodayIso()),
  open_shelf_days: String(p.open_shelf_days ?? 28),
  barcode: String(p.barcode || ""),
  approval_number: String(p.approval_number || ""),
  note: String(p.note || ""),
  save_uploaded_photo: Boolean(
    p.save_uploaded_photo && resolvedAttachedPhotos.value.length > 0,
  ),

  // take_medicine_fefo
  med_id: p.med_id ? Number(p.med_id) : 0,
  medicine_name: String(p.medicine_name || ""),
  available_qty: Number(p.available_qty ?? 0),
  amount: String(p.amount ?? 1),
  patient_profile_id: p.patient_profile_id ? Number(p.patient_profile_id) : null,
  patient_name: String(p.patient_name || ""),
  next_batch_id: p.next_batch_id ? Number(p.next_batch_id) : 0,
  next_batch_expire: String(p.next_batch_expire || ""),

  // move_medicine_location
  from_location: String(p.from_location || ""),
  target_location: String(p.target_location || ""),

  // mark_batch_opened
  batch_id: p.batch_id ? Number(p.batch_id) : 0,
  batch_expire_date: String(p.batch_expire_date || ""),
});

const badgeMeta = computed(() => {
  if (props.action.action_type === "add_medicine_or_batch") {
    return draft.mode === "append_batch" && draft.matched_medicine_id
      ? { text: "追加批次", cls: "badge-teal" }
      : { text: "新药入库", cls: "badge-teal" };
  }
  if (props.action.action_type === "take_medicine_fefo") {
    return { text: "FEFO 用药", cls: "badge-blue" };
  }
  if (props.action.action_type === "move_medicine_location") {
    return { text: "调整位置", cls: "badge-amber" };
  }
  return { text: "标记开封", cls: "badge-amber" };
});

const confirmButtonLabel = computed(() => {
  if (cardStatus.value === "executing") return "执行中...";
  if (props.action.action_type === "add_medicine_or_batch") {
    return draft.mode === "append_batch" && draft.matched_medicine_id
      ? "确认追加批次"
      : "确认入库";
  }
  if (props.action.action_type === "take_medicine_fefo") {
    return "确认按 FEFO 扣减";
  }
  if (props.action.action_type === "move_medicine_location") {
    return "确认移动位置";
  }
  return "确认标记开封";
});

const activeLocationValue = computed({
  get: () =>
    props.action.action_type === "move_medicine_location"
      ? draft.target_location
      : draft.location,
  set: (val: string) => {
    if (props.action.action_type === "move_medicine_location") {
      draft.target_location = val;
    } else {
      draft.location = val;
    }
  },
});

const mergedLocations = computed<string[]>(() => {
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const loc of [
    ...props.familyLocations,
    ...(props.locationPhotos || []).map((item) => item.location_name),
    activeLocationValue.value,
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
  return (props.locationPhotos || []).some((item) => item.location_name === loc);
}

const categoryPickerOptions = computed<PickerOptionItem[]>(() =>
  PRESET_CATEGORIES.map((cat) => ({
    value: cat,
    label: cat,
    icon: getCategoryIcon(cat),
  })),
);

const locationPickerOptions = computed<PickerOptionItem[]>(() =>
  mergedLocations.value.map((loc) => ({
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

const needsExpiryCompletion = computed(
  () =>
    props.action.action_type === "add_medicine_or_batch" &&
    !/^20\d{2}-\d{2}-\d{2}$/.test(draft.expire_date.trim()),
);

const needsLocationCompletion = computed(() => {
  if (props.action.action_type === "add_medicine_or_batch") {
    const isCreate = !(draft.mode === "append_batch" && draft.matched_medicine_id);
    return isCreate && !draft.location.trim();
  }
  if (props.action.action_type === "move_medicine_location") {
    return !draft.target_location.trim();
  }
  return false;
});

const hasMissingFields = computed(
  () => needsExpiryCompletion.value || needsLocationCompletion.value,
);

const selectedTakePatient = computed<HealthProfileOut | null>(() => {
  if (draft.patient_profile_id === null) return null;
  return (
    props.healthProfiles.find((item) => item.id === draft.patient_profile_id) ||
    null
  );
});

const previewOpenedEffectiveDate = computed(() => {
  const baseExp =
    props.action.action_type === "mark_batch_opened"
      ? draft.batch_expire_date
      : draft.expire_date;
  if (!baseExp) return "";
  return computePreviewEffectiveDate(
    baseExp,
    draft.opened_at,
    Number(draft.open_shelf_days),
  );
});

function adjustNumericField(
  field: "qty" | "amount",
  delta: number,
  maxVal?: number,
): void {
  const cur = Number(draft[field]) || 0;
  let next = Math.max(0.5, Math.round((cur + delta) * 100) / 100);
  if (maxVal !== undefined && maxVal > 0 && next > maxVal) {
    next = maxVal;
  }
  draft[field] = formatQty(next);
}

function adjustShelfDays(delta: number): void {
  const cur = Math.floor(Number(draft.open_shelf_days) || 0);
  draft.open_shelf_days = String(Math.max(1, cur + delta));
}

function applyQuickExpiry(months: number): void {
  const now = new Date();
  const base = new Date(now.getFullYear(), now.getMonth() + months, 1);
  const lastDay = new Date(base.getFullYear(), base.getMonth() + 1, 0).getDate();
  base.setDate(Math.min(now.getDate(), lastDay));
  const y = base.getFullYear();
  const m = String(base.getMonth() + 1).padStart(2, "0");
  const d = String(base.getDate()).padStart(2, "0");
  draft.expire_date = `${y}-${m}-${d}`;
}

function onExpireDateChange(e: { detail: { value: string } }): void {
  draft.expire_date = e.detail.value;
}

function onOpenedDateChange(e: { detail: { value: string } }): void {
  draft.opened_at = e.detail.value;
}

function onTakePatientChanged(id: number | null): void {
  draft.patient_profile_id = id;
  const hp = props.healthProfiles.find((item) => item.id === id);
  draft.patient_name = hp ? hp.name : "";
}

function dismissCard(): void {
  if (cardStatus.value === "executing") return;
  cardStatus.value = "dismissed";
}

function goExecutedDetail(): void {
  const medId = executedResult.value?.medicine_id;
  if (!medId) return;
  uni.navigateTo({ url: `/pages/medicine-detail/index?id=${medId}` });
}

async function handleConfirm(): Promise<void> {
  if (cardStatus.value !== "pending") return;

  let submitPayload: Record<string, unknown> = {};

  if (props.action.action_type === "add_medicine_or_batch") {
    const qty = Number(draft.qty);
    if (!Number.isFinite(qty) || qty <= 0) {
      uni.showToast({ title: "入库数量必须大于 0", icon: "none" });
      return;
    }
    if (!/^20\d{2}-\d{2}-\d{2}$/.test(draft.expire_date.trim())) {
      uni.showToast({
        title: "请先填写或选择包装有效期（YYYY-MM-DD）",
        icon: "none",
      });
      return;
    }
    const isAppend =
      draft.mode === "append_batch" && Boolean(draft.matched_medicine_id);
    if (!isAppend) {
      if (!draft.name.trim()) {
        uni.showToast({ title: "请填写药品名称", icon: "none" });
        return;
      }
      if (!draft.location.trim()) {
        uni.showToast({ title: "请填写或选择存放位置", icon: "none" });
        showLocationPicker.value = true;
        return;
      }
    }
    if (draft.is_opened) {
      const days = Math.floor(Number(draft.open_shelf_days));
      if (!Number.isFinite(days) || days <= 0) {
        uni.showToast({ title: "开封后有效天数必须大于 0", icon: "none" });
        return;
      }
    }
    submitPayload = {
      mode: isAppend ? "append_batch" : "create_medicine",
      matched_medicine_id: isAppend ? draft.matched_medicine_id : null,
      name: draft.name.trim(),
      category: draft.category.trim() || "其他常备",
      location: draft.location.trim(),
      target_group: draft.target_group,
      qty,
      unit: draft.unit.trim() || "盒",
      expire_date: draft.expire_date.trim(),
      min_stock: Math.max(0, Math.floor(Number(draft.min_stock) || 1)),
      is_opened: draft.is_opened,
      opened_at: draft.is_opened ? draft.opened_at : null,
      open_shelf_days: draft.is_opened
        ? Math.floor(Number(draft.open_shelf_days))
        : null,
      barcode: draft.barcode.trim() || null,
      approval_number: draft.approval_number.trim() || null,
      note: draft.note.trim() || null,
      save_uploaded_photo: Boolean(
        draft.save_uploaded_photo && selectedCoverPhoto.value,
      ),
      image_base64:
        draft.save_uploaded_photo && selectedCoverPhoto.value
          ? selectedCoverPhoto.value
          : null,
    };
  } else if (props.action.action_type === "take_medicine_fefo") {
    const amount = Number(draft.amount);
    if (!Number.isFinite(amount) || amount <= 0) {
      uni.showToast({ title: "取用数量必须大于 0", icon: "none" });
      return;
    }
    submitPayload = {
      med_id: draft.med_id,
      amount,
      patient_profile_id: draft.patient_profile_id,
      note: draft.note.trim() || null,
    };
  } else if (props.action.action_type === "move_medicine_location") {
    if (!draft.target_location.trim()) {
      uni.showToast({ title: "请选择或输入目标存放位置", icon: "none" });
      showLocationPicker.value = true;
      return;
    }
    submitPayload = {
      med_id: draft.med_id,
      target_location: draft.target_location.trim(),
    };
  } else {
    const days = Math.floor(Number(draft.open_shelf_days));
    if (!Number.isFinite(days) || days <= 0) {
      uni.showToast({ title: "开封后有效天数必须大于 0", icon: "none" });
      return;
    }
    submitPayload = {
      batch_id: draft.batch_id,
      opened_at: draft.opened_at || getTodayIso(),
      open_shelf_days: days,
      note: draft.note.trim() || null,
    };
  }

  cardStatus.value = "executing";
  try {
    const res = await aiAgentExecuteApi({
      action_type: props.action.action_type,
      payload: submitPayload,
    });
    executedResult.value = res;
    cardStatus.value = "executed";
    uni.showToast({ title: res.message, icon: "none", duration: 2200 });
    emit("executed", res);
  } catch {
    cardStatus.value = "pending";
  }
}
</script>

<template>
  <view
    class="agent-card"
    :class="`status-${cardStatus}`"
    :data-testid="`agent-action-card-${action.action_type}`"
  >
    <!-- 已取消状态 -->
    <view v-if="cardStatus === 'dismissed'" class="card-dismissed-row">
      <text class="card-dismissed-text">已取消：{{ action.title }}</text>
    </view>

    <!-- 已完成锁定状态 -->
    <view v-else-if="cardStatus === 'executed' && executedResult" class="card-done-box">
      <view class="card-done-head">
        <text class="card-done-pill">✓ 已完成</text>
        <text
          v-if="executedResult.medicine_id"
          class="card-done-link"
          data-testid="agent-card-detail-link"
          @click="goExecutedDetail"
        >
          查看详情 ›
        </text>
      </view>
      <text class="card-done-msg">{{ executedResult.message }}</text>
      <text v-if="executedResult.detail_summary" class="card-done-sub">
        {{ executedResult.detail_summary }}
      </text>
    </view>

    <!-- 待核对与编辑态 -->
    <template v-else>
      <view class="card-top-row">
        <text class="card-badge" :class="badgeMeta.cls">{{ badgeMeta.text }}</text>
        <text class="card-title">{{ action.title }}</text>
        <text v-if="hasMissingFields" class="card-missing-pill">待补齐</text>
      </view>

      <!-- 警告与安全提示 -->
      <view
        v-if="action.warnings.length > 0"
        class="card-warn-box"
        :class="action.risk_level === 'danger' ? 'is-danger' : 'is-caution'"
      >
        <text
          v-for="w in action.warnings"
          :key="w"
          class="card-warn-line"
        >
          {{ action.risk_level === "danger" ? "⚠ " : "• " }}{{ w }}
        </text>
      </view>

      <!-- 1. 录药 / 追加批次卡片 -->
      <view v-if="action.action_type === 'add_medicine_or_batch'" class="card-form">
        <view
          v-if="draft.matched_medicine_id"
          class="mode-switch-strip"
        >
          <text
            class="mode-pill"
            :class="{ 'is-active': draft.mode === 'append_batch' }"
            @click="draft.mode = 'append_batch'"
          >
            追加至已有「{{ draft.matched_medicine_name }}」
          </text>
          <text
            class="mode-pill"
            :class="{ 'is-active': draft.mode === 'create_medicine' }"
            @click="draft.mode = 'create_medicine'"
          >
            作为新药建档
          </text>
        </view>

        <view
          v-if="draft.mode !== 'append_batch' || !draft.matched_medicine_id"
          class="card-field-group"
        >
          <text class="card-field-label">药品名称 *</text>
          <input
            v-model="draft.name"
            class="card-input"
            type="text"
            placeholder="请输入药品名称"
          />
        </view>

        <view
          v-if="draft.mode !== 'append_batch' || !draft.matched_medicine_id"
          class="two-col-row"
        >
          <view
            class="card-picker-slot flex-1 xs-pressable"
            @click="showCategoryPicker = true"
          >
            <text class="card-slot-label">症状分类</text>
            <view class="card-slot-val-row">
              <image
                :src="getCategoryIcon(draft.category)"
                mode="aspectFit"
                class="card-cat-icon"
              />
              <text class="card-slot-val">{{ draft.category }}</text>
            </view>
          </view>

          <view
            class="card-picker-slot flex-1 xs-pressable"
            :class="{ 'is-missing': needsLocationCompletion }"
            data-testid="agent-card-location-picker"
            @click="showLocationPicker = true"
          >
            <text class="card-slot-label">存放位置 *</text>
            <text
              class="card-slot-val"
              :class="{ 'is-placeholder': !draft.location.trim() }"
            >
              {{ draft.location.trim() ? `📍 ${draft.location}` : "点击添加位置 ›" }}
            </text>
          </view>
        </view>

        <!-- 数量 + 单位 -->
        <view class="two-col-row">
          <view class="card-field-group" style="flex: 1.4">
            <text class="card-field-label">入库数量 *</text>
            <view class="mini-stepper">
              <text class="mini-step-btn" @click="adjustNumericField('qty', -1)">-</text>
              <input v-model="draft.qty" class="mini-step-input" type="digit" />
              <text class="mini-step-btn" @click="adjustNumericField('qty', 1)">+</text>
            </view>
          </view>
          <view class="card-field-group" style="flex: 0.9">
            <text class="card-field-label">单位</text>
            <view
              class="card-picker-slot compact-slot xs-pressable"
              @click="showUnitPicker = true"
            >
              <text class="card-slot-val">{{ draft.unit || "盒" }} ▾</text>
            </view>
          </view>
        </view>

        <!-- 包装有效期（防幻觉核心字段） -->
        <view
          class="expiry-slot"
          :class="{ 'is-missing': needsExpiryCompletion }"
        >
          <view class="expiry-slot-head">
            <text class="card-field-label" style="margin-bottom: 0">
              包装有效期至 (YYYY-MM-DD) *
            </text>
            <text v-if="needsExpiryCompletion" class="missing-tag">请补充效期</text>
          </view>

          <view class="expiry-edit-row">
            <input
              v-model="draft.expire_date"
              class="card-input flex-1"
              type="text"
              data-testid="agent-card-expire-input"
              placeholder="如 2027-10-01 或点右侧选日期"
            />
            <picker
              mode="date"
              :value="draft.expire_date || defaultPickerDate"
              @change="onExpireDateChange"
            >
              <view class="date-pick-btn">
                <text class="date-pick-text">选日期</text>
              </view>
            </picker>
          </view>

          <view class="quick-exp-row">
            <text class="quick-exp-chip" @click="applyQuickExpiry(6)">+6个月</text>
            <text class="quick-exp-chip" @click="applyQuickExpiry(12)">+1年</text>
            <text class="quick-exp-chip" @click="applyQuickExpiry(24)">+2年</text>
          </view>
        </view>

        <!-- 附带实拍图存储开关与多图封面切换 -->
        <view
          v-if="resolvedAttachedPhotos.length > 0"
          class="photo-attach-wrap"
        >
          <view
            class="photo-attach-row"
            @click="draft.save_uploaded_photo = !draft.save_uploaded_photo"
          >
            <image :src="selectedCoverPhoto" mode="aspectFill" class="attach-thumb" />
            <view class="attach-info">
              <text class="attach-title">
                {{
                  resolvedAttachedPhotos.length > 1
                    ? `保存第 ${selectedPhotoIdx + 1} 张实拍图为药品实物照`
                    : "将实拍图保存为药品实物对照照"
                }}
              </text>
              <text class="attach-sub">
                {{ draft.save_uploaded_photo ? "已勾选 · 入库后同步沉淀实物照" : "暂不保存实物照" }}
              </text>
            </view>
            <text class="attach-check">{{ draft.save_uploaded_photo ? "✓" : "" }}</text>
          </view>

          <view
            v-if="resolvedAttachedPhotos.length > 1"
            class="cover-pick-strip"
          >
            <text class="cover-pick-label">选用封面：</text>
            <text
              v-for="(_, idx) in resolvedAttachedPhotos"
              :key="idx"
              class="cover-pick-pill"
              :class="{ 'is-active': selectedPhotoIdx === idx }"
              :data-testid="`agent-card-cover-pick-${idx + 1}`"
              @click="selectedPhotoIdx = idx"
            >
              图 {{ idx + 1 }}
            </text>
          </view>
        </view>
      </view>

      <!-- 2. FEFO 用药登记卡片 -->
      <view v-else-if="action.action_type === 'take_medicine_fefo'" class="card-form">
        <view class="info-summary-strip">
          <text class="info-summary-line">
            药品：{{ draft.medicine_name }} · 📍 {{ draft.location }} · 可用 {{ formatQty(draft.available_qty) }} {{ draft.unit }}
          </text>
          <text v-if="draft.next_batch_id" class="info-summary-sub">
            将按 FEFO 优先扣减批号 #{{ draft.next_batch_id }}（效期至 {{ draft.next_batch_expire }}）
          </text>
        </view>

        <view class="two-col-row">
          <view class="card-field-group flex-1">
            <text class="card-field-label">取用数量（{{ draft.unit }}）</text>
            <view class="mini-stepper">
              <text
                class="mini-step-btn"
                @click="adjustNumericField('amount', -1, draft.available_qty)"
              >
                -
              </text>
              <input v-model="draft.amount" class="mini-step-input" type="digit" />
              <text
                class="mini-step-btn"
                @click="adjustNumericField('amount', 1, draft.available_qty)"
              >
                +
              </text>
            </view>
          </view>

          <view
            v-if="healthProfiles.length > 0"
            class="card-picker-slot flex-1 xs-pressable"
            @click="showPatientPicker = true"
          >
            <text class="card-slot-label">本次用药人</text>
            <text class="card-slot-val">
              {{ selectedTakePatient ? selectedTakePatient.name : "全家通用 ›" }}
            </text>
          </view>
        </view>

        <view class="card-field-group">
          <text class="card-field-label">备注（选填）</text>
          <input
            v-model="draft.note"
            class="card-input"
            type="text"
            placeholder="如：感冒发热应急取用"
          />
        </view>
      </view>

      <!-- 3. 调整存放位置卡片 -->
      <view v-else-if="action.action_type === 'move_medicine_location'" class="card-form">
        <view class="info-summary-strip">
          <text class="info-summary-line">
            药品：{{ draft.medicine_name }} · 当前位置：📍 {{ draft.from_location }}
          </text>
        </view>

        <view
          class="card-picker-slot xs-pressable"
          :class="{ 'is-missing': needsLocationCompletion }"
          data-testid="agent-card-move-picker"
          @click="showLocationPicker = true"
        >
          <text class="card-slot-label">目标存放位置 *</text>
          <text
            class="card-slot-val"
            :class="{ 'is-placeholder': !draft.target_location.trim() }"
          >
            {{ draft.target_location.trim() ? `📍 ${draft.target_location}` : "点击选择或输入新存放位置 ›" }}
          </text>
        </view>
      </view>

      <!-- 4. 标记开封卡片 -->
      <view v-else class="card-form">
        <view class="info-summary-strip">
          <text class="info-summary-line">
            药品：{{ draft.medicine_name }} · 批次 #{{ draft.batch_id }}（原包装至 {{ draft.batch_expire_date }}）
          </text>
          <text v-if="previewOpenedEffectiveDate" class="info-summary-sub">
            折算后有效截止日：{{ previewOpenedEffectiveDate }}
          </text>
        </view>

        <view class="two-col-row">
          <view class="card-field-group flex-1">
            <text class="card-field-label">开封日期</text>
            <picker mode="date" :value="draft.opened_at" @change="onOpenedDateChange">
              <view class="card-picker-slot compact-slot">
                <text class="card-slot-val">{{ draft.opened_at }}</text>
              </view>
            </picker>
          </view>

          <view class="card-field-group flex-1">
            <text class="card-field-label">开封有效天数</text>
            <view class="mini-stepper">
              <text class="mini-step-btn" @click="adjustShelfDays(-7)">-7</text>
              <input v-model="draft.open_shelf_days" class="mini-step-input" type="number" />
              <text class="mini-step-btn" @click="adjustShelfDays(7)">+7</text>
            </view>
          </view>
        </view>

        <view class="quick-exp-row">
          <text
            v-for="preset in OPEN_SHELF_PRESETS"
            :key="preset.label"
            class="quick-exp-chip"
            :class="{ 'is-active': Number(draft.open_shelf_days) === preset.days }"
            @click="draft.open_shelf_days = String(preset.days)"
          >
            {{ preset.label }}
          </text>
        </view>
      </view>

      <!-- 确认与取消操作条 -->
      <view class="card-actions-bar">
        <button
          class="btn-outline card-cancel-btn"
          :disabled="cardStatus === 'executing'"
          @click="dismissCard"
        >
          取消
        </button>
        <button
          class="btn-primary card-confirm-btn xs-pressable"
          :disabled="cardStatus === 'executing'"
          data-testid="agent-card-confirm-btn"
          @click="handleConfirm"
        >
          {{ confirmButtonLabel }}
        </button>
      </view>
    </template>

    <!-- 卡片内置选框弹窗（z-index 1200） -->
    <OptionPickerModal
      v-model:visible="showCategoryPicker"
      v-model="draft.category"
      title="选择症状分类"
      subtitle="选规范居家分类，或输入自定义（自动配「其他」图标）"
      layout="grid"
      :options="categoryPickerOptions"
      custom-placeholder="输入自定义症状分类..."
    />

    <OptionPickerModal
      v-model:visible="showLocationPicker"
      v-model="activeLocationValue"
      title="选择或添加存放位置"
      :subtitle="locationPickerOptions.length > 0 ? '选择本家庭已有分区，或在下方新建位置' : '首次录入，请手动添加家里药箱位置'"
      layout="list"
      :options="locationPickerOptions"
      empty-text="当前家庭药箱还没有存放位置，请在下方手动输入添加"
      custom-placeholder="输入存放位置名称（如：主卧床头抽屉）"
      :custom-hint-text="`参考写法：${LOCATION_HINT_EXAMPLES.join('、')}`"
    />

    <OptionPickerModal
      v-model:visible="showUnitPicker"
      v-model="draft.unit"
      title="选择库存单位"
      layout="grid"
      :options="unitPickerOptions"
      custom-placeholder="输入自定义单位..."
    />

    <PatientPickerModal
      v-model:visible="showPatientPicker"
      :model-value="draft.patient_profile_id"
      :profiles="healthProfiles"
      title="选择本次用药人"
      @update:model-value="onTakePatientChanged"
    />
  </view>
</template>

<style scoped>
.agent-card {
  background-color: #F6FBF9;
  border: 1.5px solid #BCE0D7;
  border-radius: 12px;
  padding: 12px;
  margin-top: 4px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.agent-card.status-executed {
  background-color: #EDF8F2;
  border-color: #9DD6B7;
}

.agent-card.status-dismissed {
  background-color: #F5F7F6;
  border-color: #DDE5E2;
  padding: 8px 12px;
}

.card-dismissed-text {
  font-size: 12px;
  color: var(--text-muted, #6B7B75);
}

.card-done-box {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.card-done-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.card-done-pill {
  font-size: 11px;
  font-weight: 700;
  color: #157F47;
  background-color: #D1F2DF;
  padding: 2px 8px;
  border-radius: 999px;
}

.card-done-link {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary, #0F766E);
  cursor: pointer;
}

.card-done-msg {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.card-done-sub {
  font-size: 11px;
  color: var(--text-secondary, #51635C);
}

.card-top-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.card-badge {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
  flex-shrink: 0;
}

.badge-teal {
  color: #0F766E;
  background-color: #DDF3EE;
}

.badge-blue {
  color: #1D4ED8;
  background-color: #E0EEFF;
}

.badge-amber {
  color: #B45309;
  background-color: #FEF3C7;
}

.card-title {
  flex: 1;
  min-width: 0;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.card-missing-pill {
  font-size: 10px;
  font-weight: 700;
  color: #B45309;
  background-color: #FDE68A;
  padding: 2px 7px;
  border-radius: 999px;
  flex-shrink: 0;
}

.card-warn-box {
  border-radius: 8px;
  padding: 7px 9px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.card-warn-box.is-danger {
  background-color: #FDF2F2;
  border: 1px solid #F2B8B5;
  color: #B91C1C;
}

.card-warn-box.is-caution {
  background-color: #FFFBEB;
  border: 1px solid #F3D19E;
  color: #92400E;
}

.card-warn-line {
  font-size: 11px;
  font-weight: 600;
  line-height: 1.45;
}

.card-form {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.mode-switch-strip {
  display: flex;
  gap: 6px;
}

.mode-pill {
  flex: 1;
  min-width: 0;
  height: 34px;
  line-height: 32px;
  display: block;
  text-align: center;
  font-size: 11.5px;
  font-weight: 600;
  padding: 0 8px;
  border-radius: 8px;
  background-color: #FFFFFF;
  color: var(--text-secondary, #51635C);
  border: 1px solid #D5E3DE;
  cursor: pointer;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mode-pill.is-active {
  background-color: var(--color-primary, #0F766E);
  border-color: var(--color-primary, #0F766E);
  color: #FFFFFF;
  font-weight: 700;
}

.card-field-group {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.card-field-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary, #51635C);
}

.card-input {
  height: 36px;
  background-color: #FFFFFF;
  border: 1px solid #D5E3DE;
  border-radius: 8px;
  padding: 0 10px;
  font-size: 13px;
  color: var(--text-main, #111816);
}

.two-col-row {
  display: flex;
  gap: 8px;
  align-items: stretch;
}

.flex-1 {
  flex: 1;
  min-width: 0;
}

.card-picker-slot {
  background-color: #FFFFFF;
  border: 1px solid #D5E3DE;
  border-radius: 8px;
  padding: 6px 10px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 2px;
  cursor: pointer;
}

.card-picker-slot.compact-slot {
  height: 36px;
  padding: 0 10px;
}

.card-picker-slot.is-missing {
  border-color: #D97706;
  background-color: #FFFBEB;
}

.card-slot-label {
  font-size: 10px;
  color: var(--text-muted, #6B7B75);
}

.card-slot-val-row {
  display: flex;
  align-items: center;
  gap: 5px;
}

.card-cat-icon {
  width: 16px;
  height: 16px;
  flex-shrink: 0;
}

.card-slot-val {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-main, #111816);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-slot-val.is-placeholder {
  color: #B45309;
}

.mini-stepper {
  display: flex;
  align-items: center;
  gap: 4px;
}

.mini-step-btn {
  width: 32px;
  height: 36px;
  line-height: 34px;
  text-align: center;
  border-radius: 8px;
  background-color: #FFFFFF;
  border: 1px solid #C8DDD7;
  font-size: 14px;
  font-weight: 700;
  color: var(--color-primary-dark, #0A4D46);
  flex-shrink: 0;
  cursor: pointer;
}

.mini-step-input {
  flex: 1;
  min-width: 0;
  height: 36px;
  background-color: #FFFFFF;
  border: 1px solid #D5E3DE;
  border-radius: 8px;
  text-align: center;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.expiry-slot {
  background-color: #FFFFFF;
  border: 1px solid #D5E3DE;
  border-radius: 9px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.expiry-slot.is-missing {
  background-color: #FFFBEB;
  border: 1.5px solid #D97706;
}

.expiry-slot-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.missing-tag {
  font-size: 10px;
  font-weight: 700;
  color: #B45309;
}

.expiry-edit-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.date-pick-btn {
  height: 36px;
  padding: 0 11px;
  border-radius: 8px;
  background-color: #EAF7F4;
  border: 1px solid #B5DDD4;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.date-pick-text {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark, #0A4D46);
}

.quick-exp-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.quick-exp-chip {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-primary-dark, #0A4D46);
  background-color: #EDF8F5;
  border: 1px solid #CBE5DD;
  padding: 2px 8px;
  border-radius: 999px;
  cursor: pointer;
}

.quick-exp-chip.is-active {
  background-color: var(--color-primary, #0F766E);
  border-color: var(--color-primary, #0F766E);
  color: #FFFFFF;
}

.photo-attach-wrap {
  background-color: #FFFFFF;
  border: 1px solid #D5E3DE;
  border-radius: 8px;
  padding: 6px 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.photo-attach-row {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}

.cover-pick-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding-top: 5px;
  border-top: 1px dashed #DFEAE5;
}

.cover-pick-label {
  font-size: 11px;
  color: var(--text-secondary, #51635C);
  font-weight: 600;
}

.cover-pick-pill {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary, #51635C);
  background-color: #EFF5F3;
  padding: 2px 9px;
  border-radius: 999px;
  cursor: pointer;
}

.cover-pick-pill.is-active {
  background-color: var(--color-primary, #0F766E);
  color: #FFFFFF;
}

.attach-thumb {
  width: 38px;
  height: 38px;
  border-radius: 6px;
  flex-shrink: 0;
}

.attach-info {
  flex: 1;
  min-width: 0;
}

.attach-title {
  display: block;
  font-size: 12px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.attach-sub {
  display: block;
  font-size: 10px;
  color: var(--text-secondary, #51635C);
}

.attach-check {
  width: 20px;
  height: 20px;
  line-height: 20px;
  text-align: center;
  border-radius: 6px;
  background-color: var(--color-primary, #0F766E);
  color: #FFFFFF;
  font-size: 12px;
  font-weight: 800;
}

.info-summary-strip {
  background-color: #FFFFFF;
  border: 1px solid #DFEAE5;
  border-radius: 8px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.info-summary-line {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.info-summary-sub {
  font-size: 11px;
  color: var(--color-primary-dark, #0A4D46);
}

.card-actions-bar {
  display: flex;
  gap: 8px;
  padding-top: 2px;
}

.card-cancel-btn {
  flex: 0.7;
  height: 36px;
  line-height: 34px;
  font-size: 12px;
}

.card-confirm-btn {
  flex: 1.5;
  height: 36px;
  line-height: 36px;
  font-size: 13px;
}
</style>
