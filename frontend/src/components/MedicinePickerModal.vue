<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { MedicineListItem } from "@/api/types";
import MedicineAvatar from "@/components/MedicineAvatar.vue";
import { formatQty } from "@/utils/format";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const props = withDefaults(
  defineProps<{
    visible: boolean;
    mode: "single" | "multiple";
    medicines: MedicineListItem[];
    selectedIds?: number[];
    selectedId?: number | null;
    maxSelect?: number;
    title?: string;
    subtitle?: string;
    allowClearOption?: boolean;
    showLeafletFilter?: boolean;
  }>(),
  {
    selectedIds: () => [],
    selectedId: null,
    maxSelect: 6,
    title: "选择药品",
    subtitle: "",
    allowClearOption: false,
    showLeafletFilter: false,
  },
);

const emit = defineEmits<{
  "update:visible": [val: boolean];
  confirm: [val: any];
}>();

const keyword = ref("");
const activeCategory = ref("");
const leafletFilter = ref<"all" | "missing" | "has">("all");
const draftIds = ref<number[]>([]);

watch(
  () => props.visible,
  (isVisible) => {
    if (!isVisible) return;
    keyword.value = "";
    activeCategory.value = "";
    leafletFilter.value = "all";
    draftIds.value = [...(props.selectedIds || [])];
  },
);

const categoryOptions = computed<string[]>(() => {
  const seen = new Set<string>();
  const list: string[] = [];
  for (const med of props.medicines) {
    if (med.category && !seen.has(med.category)) {
      seen.add(med.category);
      list.push(med.category);
    }
  }
  return list;
});

const filteredMedicines = computed<MedicineListItem[]>(() => {
  const kw = keyword.value.trim().toLowerCase();
  return props.medicines.filter((med) => {
    if (props.showLeafletFilter) {
      if (leafletFilter.value === "missing" && med.has_leaflet_summary) {
        return false;
      }
      if (leafletFilter.value === "has" && !med.has_leaflet_summary) {
        return false;
      }
    } else if (activeCategory.value && med.category !== activeCategory.value) {
      return false;
    }

    if (!kw) return true;
    const haystack = [
      med.name,
      med.location,
      med.category,
      med.target_group,
      med.barcode || "",
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(kw);
  });
});

function close(): void {
  emit("update:visible", false);
}

function isChecked(medId: number): boolean {
  if (props.mode === "single") {
    return props.selectedId === medId;
  }
  return draftIds.value.includes(medId);
}

function handleRowClick(med: MedicineListItem): void {
  if (props.mode === "single") {
    emit("confirm", med.id);
    close();
    return;
  }
  const idx = draftIds.value.indexOf(med.id);
  if (idx >= 0) {
    draftIds.value.splice(idx, 1);
  } else {
    if (draftIds.value.length >= props.maxSelect) {
      uni.showToast({
        title: `单次最多选择 ${props.maxSelect} 种药品`,
        icon: "none",
      });
      return;
    }
    draftIds.value.push(med.id);
  }
}

function selectClearSingle(): void {
  emit("confirm", null);
  close();
}

function clearDraft(): void {
  draftIds.value = [];
}

function confirmMultiple(): void {
  emit("confirm", [...draftIds.value]);
  close();
}
</script>

<template>
  <view v-if="visible" class="mp-mask xs-mask-in" @click="close">
    <view class="mp-sheet xs-pop-in" @click.stop>
      <view class="mp-head">
        <view>
          <text class="mp-title">{{ title }}</text>
          <text v-if="subtitle" class="mp-sub">{{ subtitle }}</text>
        </view>
        <text class="mp-close" @click="close">关闭</text>
      </view>

      <!-- 搜索框 -->
      <view class="mp-search-box">
        <text class="mp-search-icon">🔍</text>
        <input
          v-model="keyword"
          class="mp-search-input"
          type="text"
          data-testid="med-picker-search"
          placeholder="搜索药名、存放位置、分类或人群..."
        />
        <text v-if="keyword" class="mp-search-clear" @click="keyword = ''">
          清空
        </text>
      </view>

      <!-- 筛选栏 -->
      <view v-if="showLeafletFilter" class="mp-filter-row">
        <text
          class="mp-filter-chip"
          :class="{ 'is-active': leafletFilter === 'all' }"
          data-testid="leaflet-filter-all"
          @click="leafletFilter = 'all'"
        >
          全部（{{ medicines.length }}）
        </text>
        <text
          class="mp-filter-chip"
          :class="{ 'is-active': leafletFilter === 'missing' }"
          data-testid="leaflet-filter-missing"
          @click="leafletFilter = 'missing'"
        >
          尚无摘要
        </text>
        <text
          class="mp-filter-chip"
          :class="{ 'is-active': leafletFilter === 'has' }"
          data-testid="leaflet-filter-has"
          @click="leafletFilter = 'has'"
        >
          已有摘要
        </text>
      </view>

      <scroll-view
        v-else-if="categoryOptions.length > 1"
        scroll-x
        class="mp-cat-scroll"
        :show-scrollbar="false"
      >
        <view class="mp-cat-row">
          <text
            class="mp-filter-chip"
            :class="{ 'is-active': activeCategory === '' }"
            @click="activeCategory = ''"
          >
            全部分类
          </text>
          <text
            v-for="cat in categoryOptions"
            :key="cat"
            class="mp-filter-chip"
            :class="{ 'is-active': activeCategory === cat }"
            @click="activeCategory = cat"
          >
            {{ cat }}
          </text>
        </view>
      </scroll-view>

      <!-- 药品列表 -->
      <scroll-view scroll-y class="mp-scroll">
        <view class="mp-list">
          <view
            v-if="mode === 'single' && allowClearOption"
            class="mp-item"
            :class="{ 'is-picked': selectedId === null }"
            data-testid="med-picker-clear-single"
            @click="selectClearSingle"
          >
            <view class="mp-radio" :class="{ 'is-checked': selectedId === null }">
              <view v-if="selectedId === null" class="mp-radio-dot" />
            </view>
            <view class="mp-clear-thumb">
              <text class="mp-clear-thumb-text">无</text>
            </view>
            <view class="mp-info">
              <text class="mp-name">不关联药箱（仅临时查看）</text>
              <text class="mp-meta">提炼结果仅在当前页面展示，不写入具体药品档案</text>
            </view>
          </view>

          <view
            v-for="med in filteredMedicines"
            :key="med.id"
            class="mp-item"
            :class="{ 'is-picked': isChecked(med.id) }"
            :data-testid="`med-picker-item-${med.id}`"
            @click="handleRowClick(med)"
          >
            <view
              v-if="mode === 'multiple'"
              class="mp-checkbox"
              :class="{ 'is-checked': isChecked(med.id) }"
            >
              <text class="mp-check-mark">{{ isChecked(med.id) ? "✓" : "" }}</text>
            </view>
            <view
              v-else
              class="mp-radio"
              :class="{ 'is-checked': isChecked(med.id) }"
            >
              <view v-if="isChecked(med.id)" class="mp-radio-dot" />
            </view>

            <MedicineAvatar
              :image-url="med.image_url"
              :category="med.category"
              :pin-count="med.photo_annotations?.length || 0"
              size="sm"
            />

            <view class="mp-info">
              <view class="mp-name-row">
                <text class="mp-name">{{ med.name }}</text>
                <text
                  v-if="showLeafletFilter && med.has_leaflet_summary"
                  class="mp-has-leaflet"
                >
                  已有摘要
                </text>
                <text v-if="med.status === 'URGENT'" class="mp-status-urgent">
                  临期预警
                </text>
                <text v-else-if="med.status === 'EXPIRED'" class="mp-status-expired">
                  含过期
                </text>
              </view>
              <text class="mp-meta">
                📍 {{ med.location }} · {{ med.target_group }} · 余
                {{ formatQty(med.available_qty) }} {{ med.unit || "" }}
              </text>
            </view>
          </view>

          <view v-if="filteredMedicines.length === 0" class="mp-empty">
            <text class="mp-empty-text">没有匹配的药箱药品，请换个关键词试试</text>
          </view>
        </view>
      </scroll-view>

      <!-- 底部确认条 -->
      <view v-if="mode === 'multiple'" class="mp-foot">
        <view class="mp-foot-left">
          <text class="mp-count">已选 {{ draftIds.length }}/{{ maxSelect }} 种</text>
          <text v-if="draftIds.length > 0" class="mp-clear-btn" @click="clearDraft">
            清空
          </text>
        </view>
        <button
          class="btn-primary mp-confirm-btn xs-pressable"
          data-testid="med-picker-confirm"
          @click="confirmMultiple"
        >
          确认选择
        </button>
      </view>
      <view v-else class="mp-foot-single">
        <button class="btn-outline mp-cancel-btn" @click="close">取消</button>
      </view>
    </view>
  </view>
</template>

<style scoped>
.mp-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1200;
  background-color: rgba(17, 24, 22, 0.56);
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
}

.mp-sheet {
  width: 100%;
  max-width: 540px;
  margin: 0 auto;
  background-color: #FFFFFF;
  border-radius: 18px 18px 0 0;
  padding: 16px 16px 18px;
  box-sizing: border-box;
  box-shadow: 0 -8px 28px rgba(17, 24, 22, 0.16);
}

.mp-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.mp-title {
  display: block;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.mp-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary, #51635C);
  margin-top: 2px;
}

.mp-close {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary, #51635C);
  padding: 4px 8px;
  flex-shrink: 0;
  cursor: pointer;
}

.mp-search-box {
  display: flex;
  align-items: center;
  gap: 6px;
  background-color: #F4F7F6;
  border: 1px solid #DDE7E4;
  border-radius: 10px;
  padding: 0 10px;
  height: 36px;
  margin-bottom: 8px;
}

.mp-search-icon {
  font-size: 13px;
}

.mp-search-input {
  flex: 1;
  height: 34px;
  font-size: 13px;
  color: var(--text-main, #111816);
}

.mp-search-clear {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary, #51635C);
  cursor: pointer;
}

.mp-filter-row {
  display: flex;
  gap: 6px;
  margin-bottom: 8px;
}

.mp-cat-scroll {
  width: 100%;
  white-space: nowrap;
  margin-bottom: 8px;
}

.mp-cat-row {
  display: inline-flex;
  gap: 6px;
}

.mp-filter-chip {
  display: inline-block;
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary, #3C4D47);
  background-color: #F2F6F4;
  border: 1px solid #DCE7E3;
  border-radius: 999px;
  padding: 4px 10px;
  cursor: pointer;
}

.mp-filter-chip.is-active {
  background-color: var(--color-primary, #0F766E);
  border-color: var(--color-primary, #0F766E);
  color: #FFFFFF;
}

.mp-scroll {
  height: 48vh;
  max-height: 420px;
}

.mp-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding-bottom: 4px;
}

.mp-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 10px;
  border-radius: 10px;
  border: 1px solid #E2EBE7;
  background-color: #FAFCFB;
  cursor: pointer;
}

.mp-item.is-picked {
  border-color: var(--color-primary, #0F766E);
  background-color: #EDF8F5;
}

.mp-checkbox {
  width: 19px;
  height: 19px;
  border-radius: 5px;
  border: 1.5px solid #B5C7C1;
  background-color: #FFFFFF;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.mp-checkbox.is-checked {
  background-color: var(--color-primary, #0F766E);
  border-color: var(--color-primary, #0F766E);
}

.mp-check-mark {
  font-size: 12px;
  font-weight: 800;
  color: #FFFFFF;
  line-height: 1;
}

.mp-radio {
  width: 19px;
  height: 19px;
  border-radius: 999px;
  border: 1.5px solid #B5C7C1;
  background-color: #FFFFFF;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.mp-radio.is-checked {
  border-color: var(--color-primary, #0F766E);
}

.mp-radio-dot {
  width: 9px;
  height: 9px;
  border-radius: 999px;
  background-color: var(--color-primary, #0F766E);
}

.mp-clear-thumb {
  width: 42px;
  height: 42px;
  border-radius: 9px;
  background-color: #EEF3F1;
  border: 1px dashed #BFD0CA;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.mp-clear-thumb-text {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-muted, #6B7B75);
}

.mp-info {
  flex: 1;
  min-width: 0;
}

.mp-name-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}

.mp-name {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.mp-has-leaflet {
  font-size: 10px;
  font-weight: 700;
  color: #0F766E;
  background-color: #DDF3EE;
  padding: 1px 6px;
  border-radius: 999px;
}

.mp-status-urgent {
  font-size: 10px;
  font-weight: 700;
  color: #B45309;
  background-color: #FEF3C7;
  padding: 1px 6px;
  border-radius: 999px;
}

.mp-status-expired {
  font-size: 10px;
  font-weight: 700;
  color: #B91C1C;
  background-color: #FDECEC;
  padding: 1px 6px;
  border-radius: 999px;
}

.mp-meta {
  display: block;
  font-size: 11px;
  color: var(--text-secondary, #51635C);
  margin-top: 2px;
}

.mp-empty {
  padding: 28px 12px;
  text-align: center;
}

.mp-empty-text {
  font-size: 12px;
  color: var(--text-muted, #6B7B75);
}

.mp-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 10px;
  border-top: 1px solid #E8F0ED;
  margin-top: 6px;
}

.mp-foot-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.mp-count {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.mp-clear-btn {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary, #51635C);
  cursor: pointer;
}

.mp-confirm-btn {
  height: 38px;
  line-height: 38px;
  font-size: 13px;
  padding: 0 20px;
}

.mp-foot-single {
  padding-top: 10px;
  border-top: 1px solid #E8F0ED;
  margin-top: 6px;
}

.mp-cancel-btn {
  width: 100%;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
}
</style>
