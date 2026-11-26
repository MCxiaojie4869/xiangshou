<script setup lang="ts">
import { computed, getCurrentInstance, onMounted, onUnmounted, ref, watch } from "vue";
import type { PhotoAnnotationItem, PhotoPinColor } from "@/api/types";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const props = withDefaults(
  defineProps<{
    imageUrl: string;
    annotations: PhotoAnnotationItem[];
    editable?: boolean;
    compact?: boolean;
    showZoom?: boolean;
  }>(),
  {
    editable: false,
    compact: false,
    showZoom: true,
  },
);

const emit = defineEmits<{
  "update:annotations": [value: PhotoAnnotationItem[]];
  zoom: [];
}>();

const PIN_COLOR_OPTIONS: { key: PhotoPinColor; label: string; hex: string }[] = [
  { key: "red", label: "警示红", hex: "#C62828" },
  { key: "amber", label: "注意橙", hex: "#D97706" },
  { key: "teal", label: "用法青", hex: "#0D7A6F" },
  { key: "blue", label: "归属蓝", hex: "#1D4ED8" },
];

const QUICK_PIN_PRESETS = [
  "饭后服用",
  "睡前吃",
  "爸爸专用",
  "儿童减半",
  "外用禁口服",
  "开封28天内",
  "仅退烧用",
];

const stageId = `xs-photo-stage-${Math.random().toString(36).slice(2, 9)}`;
const vmInstance = getCurrentInstance();

const drafting = ref(false);
const draftX = ref(50);
const draftY = ref(50);
const draftLabel = ref("");
const draftColor = ref<PhotoPinColor>("red");
const draftScale = ref(1.0);
const activePinId = ref("");
const draggingPinId = ref("");
const draggingDraft = ref(false);

function normalizePinScale(scale?: number): number {
  if (typeof scale !== "number" || !Number.isFinite(scale)) return 1;
  return Math.min(1.5, Math.max(0.7, Math.round(scale * 100) / 100));
}

const activePinIndex = computed(() =>
  props.annotations.findIndex((item) => item.id === activePinId.value),
);
const activePin = computed(() =>
  activePinIndex.value >= 0 ? props.annotations[activePinIndex.value] : null,
);

interface ActiveDragState {
  type: "pin" | "draft";
  id?: string;
  pointerId: number;
  startClientX: number;
  startClientY: number;
  startX: number;
  startY: number;
  moved: boolean;
}

let activeDrag: ActiveDragState | null = null;
let stageDomEl: HTMLElement | null = null;
let lastPointerActionAt = 0;

function clampCoord(val: number): number {
  return Math.min(96, Math.max(4, Math.round(val * 10) / 10));
}

/* #ifdef H5 */
function getStageEl(): HTMLElement | null {
  if (stageDomEl && stageDomEl.isConnected) {
    return stageDomEl;
  }
  const el = document.getElementById(stageId);
  stageDomEl = el;
  return el;
}

function clientPointToPercent(
  clientX: number,
  clientY: number,
): { x: number; y: number } | null {
  const el = getStageEl();
  if (!el) return null;
  const rect = el.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return null;
  return {
    x: clampCoord(((clientX - rect.left) / rect.width) * 100),
    y: clampCoord(((clientY - rect.top) / rect.height) * 100),
  };
}

function preventNativeDrag(e: Event): void {
  e.preventDefault();
}

function detachWindowPointerListeners(): void {
  window.removeEventListener("pointermove", onWindowPointerMove);
  window.removeEventListener("pointerup", onWindowPointerUp);
  window.removeEventListener("pointercancel", onWindowPointerUp);
}

function cancelActiveDrag(): void {
  detachWindowPointerListeners();
  activeDrag = null;
  draggingPinId.value = "";
  draggingDraft.value = false;
}

function onWindowPointerMove(e: PointerEvent): void {
  if (!activeDrag || e.pointerId !== activeDrag.pointerId) return;
  const dxPx = e.clientX - activeDrag.startClientX;
  const dyPx = e.clientY - activeDrag.startClientY;
  if (!activeDrag.moved && Math.hypot(dxPx, dyPx) >= 3) {
    activeDrag.moved = true;
  }
  if (!activeDrag.moved) return;

  e.preventDefault();
  const el = getStageEl();
  const rect = el?.getBoundingClientRect();
  if (!rect || rect.width <= 0 || rect.height <= 0) return;

  const nextX = clampCoord(activeDrag.startX + (dxPx / rect.width) * 100);
  const nextY = clampCoord(activeDrag.startY + (dyPx / rect.height) * 100);

  if (activeDrag.type === "draft") {
    draftX.value = nextX;
    draftY.value = nextY;
    return;
  }

  if (activeDrag.id) {
    const targetId = activeDrag.id;
    emit(
      "update:annotations",
      props.annotations.map((item) =>
        item.id === targetId ? { ...item, x: nextX, y: nextY } : item,
      ),
    );
    activePinId.value = targetId;
  }
}

function onWindowPointerUp(e: PointerEvent): void {
  if (!activeDrag || e.pointerId !== activeDrag.pointerId) return;
  const finished = activeDrag;
  lastPointerActionAt = Date.now();
  cancelActiveDrag();

  if (finished.type === "pin" && finished.id) {
    if (!finished.moved) {
      selectPin(finished.id);
    } else {
      activePinId.value = finished.id;
    }
  }
}

function attachWindowPointerListeners(): void {
  window.addEventListener("pointermove", onWindowPointerMove, { passive: false });
  window.addEventListener("pointerup", onWindowPointerUp);
  window.addEventListener("pointercancel", onWindowPointerUp);
}

function onStagePointerDown(e: PointerEvent): void {
  if (!props.editable) return;
  if (e.pointerType === "mouse" && e.button !== 0) return;

  lastPointerActionAt = Date.now();
  cancelActiveDrag();

  const targetEl = e.target as HTMLElement | null;
  const pinNode = targetEl?.closest?.("[data-pin-id]") as HTMLElement | null;
  if (pinNode) {
    const pinId = pinNode.getAttribute("data-pin-id") || "";
    const pin = props.annotations.find((item) => item.id === pinId);
    if (!pin) return;
    e.preventDefault();
    activeDrag = {
      type: "pin",
      id: pin.id,
      pointerId: e.pointerId,
      startClientX: e.clientX,
      startClientY: e.clientY,
      startX: pin.x,
      startY: pin.y,
      moved: false,
    };
    draggingPinId.value = pin.id;
    attachWindowPointerListeners();
    return;
  }

  const draftNode = targetEl?.closest?.("[data-pin-draft]") as HTMLElement | null;
  if (draftNode && drafting.value) {
    e.preventDefault();
    activeDrag = {
      type: "draft",
      pointerId: e.pointerId,
      startClientX: e.clientX,
      startClientY: e.clientY,
      startX: draftX.value,
      startY: draftY.value,
      moved: false,
    };
    draggingDraft.value = true;
    attachWindowPointerListeners();
    return;
  }

  if (!drafting.value && props.annotations.length >= 8) {
    uni.showToast({ title: "每张药盒图最多添加 8 个标记", icon: "none" });
    return;
  }

  const pos = clientPointToPercent(e.clientX, e.clientY);
  if (!pos) return;
  e.preventDefault();
  if (!drafting.value) {
    draftLabel.value = "";
  }
  draftX.value = pos.x;
  draftY.value = pos.y;
  drafting.value = true;

  activeDrag = {
    type: "draft",
    pointerId: e.pointerId,
    startClientX: e.clientX,
    startClientY: e.clientY,
    startX: pos.x,
    startY: pos.y,
    moved: false,
  };
  draggingDraft.value = true;
  attachWindowPointerListeners();
}
/* #endif */

/* #ifndef H5 */
interface StageRect {
  left: number;
  top: number;
  width: number;
  height: number;
}

interface MpDragState {
  type: "pin" | "draft";
  id?: string;
  startClientX: number;
  startClientY: number;
  startX: number;
  startY: number;
  moved: boolean;
}

let mpStageRect: StageRect | null = null;
let mpActiveDrag: MpDragState | null = null;
let lastMpTouchClient: { x: number; y: number; at: number } | null = null;
let lastMpDragEndedAt = 0;

function measureStageRectMp(): Promise<StageRect | null> {
  return new Promise((resolve) => {
    const query = uni.createSelectorQuery();
    const scoped = vmInstance?.proxy ? query.in(vmInstance.proxy) : query;
    scoped
      .select(`#${stageId}`)
      .boundingClientRect((res) => {
        const rect = Array.isArray(res) ? res[0] : res;
        if (rect && rect.width && rect.height) {
          const parsed: StageRect = {
            left: Number(rect.left || 0),
            top: Number(rect.top || 0),
            width: Number(rect.width),
            height: Number(rect.height),
          };
          mpStageRect = parsed;
          resolve(parsed);
          return;
        }
        resolve(mpStageRect);
      })
      .exec();
  });
}

function measureViewportScrollTopMp(): Promise<number> {
  return new Promise((resolve) => {
    uni
      .createSelectorQuery()
      .selectViewport()
      .scrollOffset((res) => {
        const info = Array.isArray(res) ? res[0] : res;
        resolve(Number(info?.scrollTop || 0));
      })
      .exec();
  });
}
/* #endif */

function onImageLoad(): void {
  /* #ifndef H5 */
  measureStageRectMp();
  /* #endif */
}

function onMpStageTouchStart(e: Record<string, any>): void {
  /* #ifndef H5 */
  if (!props.editable) return;
  const touch = e?.touches?.[0] || e?.changedTouches?.[0];
  const cx = Number(touch?.clientX ?? NaN);
  const cy = Number(touch?.clientY ?? NaN);
  if (Number.isFinite(cx) && Number.isFinite(cy)) {
    lastMpTouchClient = { x: cx, y: cy, at: Date.now() };
  }
  measureStageRectMp();
  /* #endif */
}

function onMpPinTouchStart(pinId: string, e: Record<string, any>): void {
  /* #ifndef H5 */
  if (!props.editable) return;
  const pin = props.annotations.find((item) => item.id === pinId);
  const touch = e?.touches?.[0] || e?.changedTouches?.[0];
  const cx = Number(touch?.clientX ?? NaN);
  const cy = Number(touch?.clientY ?? NaN);
  if (!pin || !Number.isFinite(cx) || !Number.isFinite(cy)) return;
  mpActiveDrag = {
    type: "pin",
    id: pin.id,
    startClientX: cx,
    startClientY: cy,
    startX: pin.x,
    startY: pin.y,
    moved: false,
  };
  draggingPinId.value = pin.id;
  measureStageRectMp();
  /* #endif */
}

function onMpDraftTouchStart(e: Record<string, any>): void {
  /* #ifndef H5 */
  if (!props.editable || !drafting.value) return;
  const touch = e?.touches?.[0] || e?.changedTouches?.[0];
  const cx = Number(touch?.clientX ?? NaN);
  const cy = Number(touch?.clientY ?? NaN);
  if (!Number.isFinite(cx) || !Number.isFinite(cy)) return;
  mpActiveDrag = {
    type: "draft",
    startClientX: cx,
    startClientY: cy,
    startX: draftX.value,
    startY: draftY.value,
    moved: false,
  };
  draggingDraft.value = true;
  measureStageRectMp();
  /* #endif */
}

function onMpTouchMove(e: Record<string, any>): void {
  /* #ifndef H5 */
  if (!mpActiveDrag || !mpStageRect || mpStageRect.width <= 0 || mpStageRect.height <= 0) {
    return;
  }
  const touch = e?.touches?.[0] || e?.changedTouches?.[0];
  const cx = Number(touch?.clientX ?? NaN);
  const cy = Number(touch?.clientY ?? NaN);
  if (!Number.isFinite(cx) || !Number.isFinite(cy)) return;

  const dxPx = cx - mpActiveDrag.startClientX;
  const dyPx = cy - mpActiveDrag.startClientY;
  if (!mpActiveDrag.moved && Math.hypot(dxPx, dyPx) >= 3) {
    mpActiveDrag.moved = true;
  }
  if (!mpActiveDrag.moved) return;

  const nextX = clampCoord(mpActiveDrag.startX + (dxPx / mpStageRect.width) * 100);
  const nextY = clampCoord(mpActiveDrag.startY + (dyPx / mpStageRect.height) * 100);

  if (mpActiveDrag.type === "draft") {
    draftX.value = nextX;
    draftY.value = nextY;
    return;
  }

  if (mpActiveDrag.id) {
    const targetId = mpActiveDrag.id;
    emit(
      "update:annotations",
      props.annotations.map((item) =>
        item.id === targetId ? { ...item, x: nextX, y: nextY } : item,
      ),
    );
    activePinId.value = targetId;
  }
  /* #endif */
}

function onMpTouchEnd(): void {
  /* #ifndef H5 */
  if (!mpActiveDrag) return;
  const finished = mpActiveDrag;
  mpActiveDrag = null;
  draggingPinId.value = "";
  draggingDraft.value = false;
  if (finished.moved) {
    lastMpDragEndedAt = Date.now();
  }
  /* #endif */
}

onMounted(() => {
  /* #ifdef H5 */
  const el = getStageEl();
  if (el) {
    el.addEventListener("pointerdown", onStagePointerDown);
    el.addEventListener("dragstart", preventNativeDrag);
  }
  /* #endif */
  /* #ifndef H5 */
  measureStageRectMp();
  /* #endif */
});

onUnmounted(() => {
  /* #ifdef H5 */
  cancelActiveDrag();
  if (stageDomEl) {
    stageDomEl.removeEventListener("pointerdown", onStagePointerDown);
    stageDomEl.removeEventListener("dragstart", preventNativeDrag);
    stageDomEl = null;
  }
  /* #endif */
  /* #ifndef H5 */
  mpActiveDrag = null;
  /* #endif */
});

watch(
  () => props.editable,
  (val) => {
    if (!val) {
      /* #ifdef H5 */
      cancelActiveDrag();
      /* #endif */
      /* #ifndef H5 */
      mpActiveDrag = null;
      draggingPinId.value = "";
      draggingDraft.value = false;
      /* #endif */
      drafting.value = false;
      draftLabel.value = "";
      draftScale.value = 1.0;
    }
  },
);

async function handleStageClick(e: Record<string, any>): Promise<void> {
  if (!props.editable) {
    activePinId.value = "";
    return;
  }
  /* #ifdef H5 */
  if (Date.now() - lastPointerActionAt < 450) {
    return;
  }
  /* #endif */
  /* #ifndef H5 */
  if (Date.now() - lastMpDragEndedAt < 400) {
    return;
  }
  if (!drafting.value && props.annotations.length >= 8) {
    uni.showToast({ title: "每张药盒图最多添加 8 个标记", icon: "none" });
    return;
  }
  const rect = await measureStageRectMp();
  let clientX = NaN;
  let clientY = NaN;
  if (lastMpTouchClient && Date.now() - lastMpTouchClient.at < 600) {
    clientX = lastMpTouchClient.x;
    clientY = lastMpTouchClient.y;
  } else if (
    Number.isFinite(Number(e?.detail?.x)) &&
    Number.isFinite(Number(e?.detail?.y))
  ) {
    const scrollTop = await measureViewportScrollTopMp();
    clientX = Number(e.detail.x);
    clientY = Number(e.detail.y) - scrollTop;
  }
  if (!drafting.value) {
    draftLabel.value = "";
  }
  if (
    rect &&
    rect.width > 0 &&
    rect.height > 0 &&
    Number.isFinite(clientX) &&
    Number.isFinite(clientY)
  ) {
    draftX.value = clampCoord(((clientX - rect.left) / rect.width) * 100);
    draftY.value = clampCoord(((clientY - rect.top) / rect.height) * 100);
  } else {
    draftX.value = 50;
    draftY.value = 50;
  }
  drafting.value = true;
  return;
  /* #endif */

  if (!drafting.value && props.annotations.length >= 8) {
    uni.showToast({ title: "每张药盒图最多添加 8 个标记", icon: "none" });
    return;
  }
  if (!drafting.value) {
    draftLabel.value = "";
  }
  draftX.value = 50;
  draftY.value = 50;
  drafting.value = true;
}

function handlePinClick(id: string): void {
  /* #ifdef H5 */
  if (props.editable && Date.now() - lastPointerActionAt < 450) {
    return;
  }
  /* #endif */
  /* #ifndef H5 */
  if (props.editable && Date.now() - lastMpDragEndedAt < 400) {
    return;
  }
  /* #endif */
  selectPin(id);
}

function onDraftScaleChange(e: Record<string, any>): void {
  const raw = Number(e?.detail?.value);
  if (Number.isFinite(raw)) {
    draftScale.value = normalizePinScale(raw / 100);
  }
}

function stepDraftScale(delta: number): void {
  draftScale.value = normalizePinScale(draftScale.value + delta);
}

function updateActivePinScale(nextScale: number): void {
  if (!activePin.value) return;
  const targetId = activePin.value.id;
  const clamped = normalizePinScale(nextScale);
  emit(
    "update:annotations",
    props.annotations.map((item) =>
      item.id === targetId ? { ...item, scale: clamped } : item,
    ),
  );
}

function onActivePinScaleChange(e: Record<string, any>): void {
  const raw = Number(e?.detail?.value);
  if (Number.isFinite(raw)) {
    updateActivePinScale(raw / 100);
  }
}

function stepActivePinScale(delta: number): void {
  if (!activePin.value) return;
  updateActivePinScale(normalizePinScale(activePin.value.scale) + delta);
}

function confirmDraftPin(): void {
  const cleaned = draftLabel.value.trim();
  if (!cleaned) {
    uni.showToast({ title: "请输入或选择标记说明", icon: "none" });
    return;
  }
  const nextPin: PhotoAnnotationItem = {
    id: `pin_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
    x: draftX.value,
    y: draftY.value,
    label: cleaned.slice(0, 36),
    color: draftColor.value,
    scale: normalizePinScale(draftScale.value),
  };
  emit("update:annotations", [...props.annotations, nextPin]);
  activePinId.value = nextPin.id;
  drafting.value = false;
  draftLabel.value = "";
  draftScale.value = 1.0;
}

function cancelDraftPin(): void {
  drafting.value = false;
  draftLabel.value = "";
  draftScale.value = 1.0;
}

function removePin(id: string): void {
  emit(
    "update:annotations",
    props.annotations.filter((item) => item.id !== id),
  );
  if (activePinId.value === id) {
    activePinId.value = "";
  }
}

function selectPin(id: string): void {
  activePinId.value = activePinId.value === id ? "" : id;
}

function pinToneClass(color: string | undefined): string {
  if (color === "amber" || color === "teal" || color === "blue") {
    return `pin-${color}`;
  }
  return "pin-red";
}
</script>

<template>
  <view class="annotator-root" :class="{ 'is-compact': compact }">
    <view v-if="editable" class="annotator-hint-row">
      <text class="annotator-hint-text">
        轻点照片落点，按住图钉可自由拖动位置（最多 8 个）
      </text>
      <text class="annotator-count-pill">{{ annotations.length }} / 8</text>
    </view>

    <view
      :id="stageId"
      class="annotator-stage"
      :class="{ 'is-compact': compact, 'is-editable': editable }"
      @touchstart="onMpStageTouchStart"
      @click="handleStageClick"
    >
      <image :src="imageUrl" mode="widthFix" class="annotator-img" @load="onImageLoad" />

      <view
        v-if="!editable && showZoom"
        class="stage-zoom-btn xs-pressable"
        @click.stop="emit('zoom')"
      >
        <text class="stage-zoom-text">放大对照</text>
      </view>

      <!-- 已有图钉标注层 -->
      <view
        v-for="(pin, idx) in annotations"
        :key="pin.id"
        :data-pin-id="pin.id"
        class="pin-anchor"
        :class="[
          pinToneClass(pin.color),
          {
            'is-editable': editable,
            'is-dragging': draggingPinId === pin.id,
            'is-active': activePinId === pin.id,
            'is-flip-left': pin.x > 56,
            'is-flip-up': pin.y > 82,
          },
        ]"
        :style="{
          left: `${pin.x}%`,
          top: `${pin.y}%`,
          transform: `translate(-50%, -50%) scale(${normalizePinScale(pin.scale)})`,
        }"
        @touchstart="onMpPinTouchStart(pin.id, $event)"
        @touchmove.stop.prevent="onMpTouchMove"
        @touchend="onMpTouchEnd"
        @touchcancel="onMpTouchEnd"
        @click.stop="handlePinClick(pin.id)"
      >
        <view class="pin-dot">
          <text class="pin-num">{{ idx + 1 }}</text>
        </view>
        <view class="pin-bubble">
          <text class="pin-label">{{ pin.label }}</text>
        </view>
      </view>

      <!-- 正在落的草稿位置十字/图钉预览 -->
      <view
        v-if="editable && drafting"
        data-pin-draft="true"
        class="pin-anchor pin-draft"
        :class="[
          pinToneClass(draftColor),
          {
            'is-editable': editable,
            'is-dragging': draggingDraft,
          },
        ]"
        :style="{
          left: `${draftX}%`,
          top: `${draftY}%`,
          transform: `translate(-50%, -50%) scale(${normalizePinScale(draftScale)})`,
        }"
        @touchstart="onMpDraftTouchStart"
        @touchmove.stop.prevent="onMpTouchMove"
        @touchend="onMpTouchEnd"
        @touchcancel="onMpTouchEnd"
        @click.stop
      >
        <view class="pin-dot pin-dot-draft">
          <text class="pin-num">+</text>
        </view>
      </view>
    </view>

    <!-- 落点后的打标输入面板 -->
    <view v-if="editable && drafting" class="draft-editor" @click.stop>
      <view class="draft-head">
        <text class="draft-title">添加图钉标记</text>
        <text class="draft-coord">位置 {{ Math.round(draftX) }}%, {{ Math.round(draftY) }}%</text>
      </view>

      <input
        v-model="draftLabel"
        class="draft-input"
        type="text"
        maxlength="36"
        placeholder="输入标记文字（如：红笔画圈 · 饭后吃 1 袋）"
        @confirm="confirmDraftPin"
      />

      <view class="quick-presets">
        <text
          v-for="preset in QUICK_PIN_PRESETS"
          :key="preset"
          class="preset-tag"
          :class="{ 'is-active': draftLabel === preset }"
          @click="draftLabel = preset"
        >
          {{ preset }}
        </text>
      </view>

      <view class="color-row">
        <view
          v-for="opt in PIN_COLOR_OPTIONS"
          :key="opt.key"
          class="color-chip"
          :class="{ 'is-selected': draftColor === opt.key }"
          @click="draftColor = opt.key"
        >
          <view class="color-swatch" :style="{ backgroundColor: opt.hex }" />
          <text class="color-name">{{ opt.label }}</text>
        </view>
      </view>

      <view class="scale-control">
        <view class="scale-head">
          <text class="scale-label">标记大小</text>
          <view class="scale-head-right">
            <text class="scale-value">{{ Math.round(draftScale * 100) }}%</text>
            <text
              v-if="Math.abs(draftScale - 1) > 0.01"
              class="scale-reset"
              @click="draftScale = 1"
            >
              重置
            </text>
          </view>
        </view>
        <view class="scale-slider-row">
          <text
            class="scale-step-btn"
            data-scale-step="draft-minus"
            @click="stepDraftScale(-0.1)"
          >
            −
          </text>
          <slider
            class="scale-slider"
            :value="Math.round(draftScale * 100)"
            :min="70"
            :max="150"
            :step="5"
            activeColor="#0D7A6F"
            backgroundColor="#D6E6E2"
            :block-size="18"
            block-color="#0D7A6F"
            @changing="onDraftScaleChange"
            @change="onDraftScaleChange"
          />
          <text
            class="scale-step-btn"
            data-scale-step="draft-plus"
            @click="stepDraftScale(0.1)"
          >
            +
          </text>
        </view>
      </view>

      <view class="draft-actions">
        <button class="btn-outline draft-btn" @click="cancelDraftPin">取消</button>
        <button class="btn-primary draft-btn xs-pressable" @click="confirmDraftPin">
          确认落点标记
        </button>
      </view>
    </view>

    <!-- 选中已有图钉的大小调整栏 -->
    <view v-if="editable && !drafting && activePin" class="selected-pin-bar" @click.stop>
      <view class="scale-head">
        <text class="selected-pin-title">
          调整 #{{ activePinIndex + 1 }}「{{ activePin.label }}」大小
        </text>
        <view class="scale-head-right">
          <text class="scale-value">
            {{ Math.round(normalizePinScale(activePin.scale) * 100) }}%
          </text>
          <text
            v-if="Math.abs(normalizePinScale(activePin.scale) - 1) > 0.01"
            class="scale-reset"
            @click="updateActivePinScale(1)"
          >
            重置
          </text>
          <text class="selected-pin-del" @click="removePin(activePin.id)">删除</text>
        </view>
      </view>
      <view class="scale-slider-row">
        <text
          class="scale-step-btn"
          data-scale-step="active-minus"
          @click="stepActivePinScale(-0.1)"
        >
          −
        </text>
        <slider
          class="scale-slider"
          :value="Math.round(normalizePinScale(activePin.scale) * 100)"
          :min="70"
          :max="150"
          :step="5"
          activeColor="#0D7A6F"
          backgroundColor="#D6E6E2"
          :block-size="18"
          block-color="#0D7A6F"
          @changing="onActivePinScaleChange"
          @change="onActivePinScaleChange"
        />
        <text
          class="scale-step-btn"
          data-scale-step="active-plus"
          @click="stepActivePinScale(0.1)"
        >
          +
        </text>
      </view>
    </view>

    <!-- 底部标记芯片一览 -->
    <view v-if="annotations.length > 0" class="pin-chip-list">
      <view
        v-for="(pin, idx) in annotations"
        :key="pin.id"
        class="pin-chip"
        :class="[pinToneClass(pin.color), { 'is-active': activePinId === pin.id }]"
        @click.stop="selectPin(pin.id)"
      >
        <text class="pin-chip-index">#{{ idx + 1 }}</text>
        <text class="pin-chip-text">{{ pin.label }}</text>
        <text
          v-if="editable"
          class="pin-chip-del"
          @click.stop="removePin(pin.id)"
        >
          ×
        </text>
      </view>
    </view>
  </view>
</template>

<style scoped>
.annotator-root {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.annotator-hint-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.annotator-hint-text {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-primary-dark);
  flex: 1;
}

.annotator-count-pill {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
  flex-shrink: 0;
}

.annotator-stage {
  position: relative;
  width: 100%;
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid #C8DDD7;
  background-color: #F4F9F8;
  user-select: none;
}

.annotator-stage.is-compact {
  max-width: 260px;
  margin: 0 auto;
}

.annotator-stage.is-editable {
  cursor: crosshair;
  touch-action: none;
}

.annotator-img {
  width: 100%;
  display: block;
  pointer-events: none;
  user-select: none;
  -webkit-user-drag: none;
}

.stage-zoom-btn {
  position: absolute;
  top: 8px;
  right: 8px;
  z-index: 4;
  background-color: rgba(17, 24, 22, 0.68);
  border-radius: 999px;
  padding: 3px 10px;
  cursor: pointer;
}

.stage-zoom-text {
  font-size: 11px;
  font-weight: 700;
  color: #FFFFFF;
}

.pin-anchor {
  position: absolute;
  width: 26px;
  height: 26px;
  transform: translate(-50%, -50%);
  z-index: 5;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  user-select: none;
}

.pin-anchor.is-editable {
  cursor: grab;
  touch-action: none;
}

.pin-anchor.is-active {
  z-index: 8;
}

.pin-anchor.is-dragging {
  cursor: grabbing;
  z-index: 14;
}

.pin-dot {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 2px solid #FFFFFF;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.28);
  flex-shrink: 0;
}

.pin-anchor.is-active .pin-dot {
  transform: scale(1.16);
}

.pin-anchor.is-dragging .pin-dot {
  transform: scale(1.2);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.34);
}

.pin-dot-draft {
  animation: xsPulseDot 1.1s ease-in-out infinite;
}

@keyframes xsPulseDot {
  0%,
  100% {
    transform: scale(1);
  }
  50% {
    transform: scale(1.18);
  }
}

.pin-num {
  font-size: 11px;
  font-weight: 800;
  color: #FFFFFF;
  line-height: 1;
}

.pin-bubble {
  position: absolute;
  left: calc(100% + 4px);
  top: 50%;
  transform: translateY(-50%);
  width: max-content;
  border-radius: 999px;
  padding: 2px 8px;
  border: 1.5px solid #FFFFFF;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.22);
  max-width: 148px;
}

.pin-anchor.is-flip-left .pin-bubble {
  left: auto;
  right: calc(100% + 4px);
}

.pin-anchor.is-flip-up .pin-bubble {
  top: auto;
  bottom: calc(100% + 4px);
  transform: none;
}

.pin-label {
  font-size: 11px;
  font-weight: 700;
  color: #FFFFFF;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  display: block;
}

.pin-red .pin-dot,
.pin-red .pin-bubble {
  background-color: #C62828;
}

.pin-amber .pin-dot,
.pin-amber .pin-bubble {
  background-color: #D97706;
}

.pin-teal .pin-dot,
.pin-teal .pin-bubble {
  background-color: #0D7A6F;
}

.pin-blue .pin-dot,
.pin-blue .pin-bubble {
  background-color: #1D4ED8;
}

.draft-editor {
  background-color: #F6FBF9;
  border: 1.5px solid #9CD0C7;
  border-radius: 12px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.draft-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.draft-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.draft-coord {
  font-size: 11px;
  color: var(--text-muted);
}

.draft-input {
  width: 100%;
  height: 38px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 10px;
  font-size: 13px;
  color: var(--text-main);
}

.quick-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.preset-tag {
  font-size: 11px;
  font-weight: 600;
  padding: 3px 9px;
  border-radius: 999px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  color: var(--text-secondary);
  cursor: pointer;
}

.preset-tag.is-active {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
  color: #FFFFFF;
}

.color-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.color-chip {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 4px 9px;
  border-radius: 999px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  cursor: pointer;
}

.color-chip.is-selected {
  border-color: var(--color-primary);
  background-color: var(--color-primary-soft);
}

.color-swatch {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.color-name {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-main);
}

.draft-actions {
  display: flex;
  gap: 8px;
}

.draft-btn {
  flex: 1;
  height: 36px;
  line-height: 34px;
  font-size: 13px;
}

.scale-control {
  display: flex;
  flex-direction: column;
  gap: 4px;
  background-color: #FFFFFF;
  border: 1px solid #D7EAE5;
  border-radius: 10px;
  padding: 6px 10px;
}

.selected-pin-bar {
  display: flex;
  flex-direction: column;
  gap: 4px;
  background-color: #F6FBF9;
  border: 1.5px solid #9CD0C7;
  border-radius: 12px;
  padding: 8px 12px;
}

.scale-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.scale-label,
.selected-pin-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.scale-head-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.scale-value {
  font-size: 12px;
  font-weight: 800;
  color: var(--color-primary);
}

.scale-reset {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 7px;
  border-radius: 999px;
  cursor: pointer;
}

.selected-pin-del {
  font-size: 11px;
  font-weight: 700;
  color: #C62828;
  background-color: #FDECEC;
  padding: 2px 7px;
  border-radius: 999px;
  cursor: pointer;
}

.scale-slider-row {
  display: flex;
  align-items: center;
  gap: 4px;
}

.scale-slider {
  flex: 1;
  margin: 0 4px;
}

.scale-step-btn {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  border: 1px solid #C8DDD7;
  background-color: #FFFFFF;
  color: var(--color-primary-dark);
  font-size: 15px;
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
  flex-shrink: 0;
  cursor: pointer;
  user-select: none;
}

.pin-chip-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.pin-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 9px;
  border-radius: 999px;
  border: 1px solid transparent;
  cursor: pointer;
}

.pin-chip.pin-red {
  background-color: #FDECEC;
  border-color: #F5B8B8;
  color: #B71C1C;
}

.pin-chip.pin-amber {
  background-color: #FEF3C7;
  border-color: #F6D57A;
  color: #B45309;
}

.pin-chip.pin-teal {
  background-color: #E6F5F3;
  border-color: #A9D9D1;
  color: #0A4D46;
}

.pin-chip.pin-blue {
  background-color: #EBF2FE;
  border-color: #B8D0FA;
  color: #1E40AF;
}

.pin-chip.is-active {
  box-shadow: 0 0 0 1.5px currentColor;
}

.pin-chip-index {
  font-size: 10px;
  font-weight: 800;
}

.pin-chip-text {
  font-size: 11px;
  font-weight: 700;
}

.pin-chip-del {
  font-size: 14px;
  font-weight: 700;
  padding-left: 2px;
  line-height: 1;
}
</style>
