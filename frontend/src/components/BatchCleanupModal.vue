<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { bulkDiscardBatchesApi, listExpiredBatchesApi } from "@/api/batch";
import { resolveMediaUrl } from "@/api/request";
import type { ExpiredBatchItemOut } from "@/api/types";
import { formatQty } from "@/utils/format";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const props = defineProps<{
  visible: boolean;
}>();

const emit = defineEmits<{
  close: [];
  cleaned: [count: number];
}>();

const loading = ref(false);
const submitting = ref(false);
const items = ref<ExpiredBatchItemOut[]>([]);
const selectedIds = ref<number[]>([]);
const noteInput = ref("一键批量过期清理");

const allSelected = computed(
  () => items.value.length > 0 && selectedIds.value.length === items.value.length,
);

watch(
  () => props.visible,
  (isVisible) => {
    if (isVisible) {
      noteInput.value = "一键批量过期清理";
      loadExpired();
    }
  },
);

async function loadExpired(): Promise<void> {
  loading.value = true;
  try {
    const list = await listExpiredBatchesApi();
    items.value = list;
    selectedIds.value = list.map((it) => it.batch_id);
  } catch {
    // error toast handled by request wrapper
  } finally {
    loading.value = false;
  }
}

function toggleSelect(batchId: number): void {
  if (selectedIds.value.includes(batchId)) {
    selectedIds.value = selectedIds.value.filter((id) => id !== batchId);
  } else {
    selectedIds.value = [...selectedIds.value, batchId];
  }
}

function toggleSelectAll(): void {
  if (allSelected.value) {
    selectedIds.value = [];
  } else {
    selectedIds.value = items.value.map((it) => it.batch_id);
  }
}

async function handleConfirmCleanup(): Promise<void> {
  if (submitting.value || selectedIds.value.length === 0) return;
  submitting.value = true;
  try {
    const res = await bulkDiscardBatchesApi({
      batch_ids: selectedIds.value,
      note: noteInput.value.trim() || undefined,
    });
    uni.showToast({ title: res.message, icon: "success" });
    emit("cleaned", res.discarded_count);
    emit("close");
  } catch {
    // error toast handled by request wrapper
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <view
    v-if="visible"
    class="cleanup-mask xs-mask-in"
    @click="!submitting && emit('close')"
  >
    <view class="cleanup-card xs-pop-in" @click.stop>
      <view class="cleanup-head">
        <view>
          <text class="cleanup-title">一键批量过期清理</text>
          <text class="cleanup-sub">
            集中将已过期库存批次清零并写入 DISCARD 操作流水
          </text>
        </view>
        <text
          v-if="items.length > 0"
          class="select-all-link"
          @click="toggleSelectAll"
        >
          {{ allSelected ? "取消全选" : "全选" }}
        </text>
      </view>

      <view v-if="loading" class="cleanup-empty">
        <text class="cleanup-empty-text">正在扫描已过期库存批次...</text>
      </view>

      <view v-else-if="items.length === 0" class="cleanup-empty">
        <text class="cleanup-empty-text">当前没有待清理的已过期库存 ✓</text>
      </view>

      <template v-else>
        <scroll-view class="cleanup-list" scroll-y>
          <view
            v-for="item in items"
            :key="item.batch_id"
            class="cleanup-row xs-pressable"
            :class="{ 'is-checked': selectedIds.includes(item.batch_id) }"
            @click="toggleSelect(item.batch_id)"
          >
            <view
              class="cleanup-check"
              :class="{ 'is-checked': selectedIds.includes(item.batch_id) }"
            >
              <text class="cleanup-check-mark">
                {{ selectedIds.includes(item.batch_id) ? "✓" : "" }}
              </text>
            </view>

            <image
              v-if="item.image_url"
              :src="resolveMediaUrl(item.image_url)"
              mode="aspectFill"
              class="cleanup-thumb"
            />
            <view class="cleanup-info">
              <view class="cleanup-name-row">
                <text class="cleanup-name">{{ item.medicine_name }}</text>
                <text v-if="item.is_opened" class="cleanup-opened-tag">已开封折算</text>
              </view>
              <text class="cleanup-meta">
                {{ item.location }} · 余 {{ formatQty(item.qty) }} {{ item.unit }} · 有效至 {{ item.effective_expire_date }}
              </text>
            </view>

            <text class="cleanup-exp-pill">
              {{ item.expired_days > 0 ? `过期 ${item.expired_days} 天` : "今日到期" }}
            </text>
          </view>
        </scroll-view>

        <view class="note-row">
          <text class="note-label">清理备注</text>
          <input
            v-model="noteInput"
            class="note-input"
            type="text"
            maxlength="100"
            placeholder="填写批量清理原因（选填）"
          />
        </view>
      </template>

      <view class="cleanup-footer">
        <button
          class="btn-outline cleanup-btn"
          :disabled="submitting"
          @click="emit('close')"
        >
          取消
        </button>
        <button
          v-if="items.length > 0"
          class="btn-danger-solid cleanup-btn cleanup-confirm-btn xs-pressable"
          :disabled="submitting || selectedIds.length === 0"
          @click="handleConfirmCleanup"
        >
          {{
            submitting
              ? "清理中..."
              : `确认批量清理（${selectedIds.length} 批）`
          }}
        </button>
      </view>
    </view>
  </view>
</template>

<style scoped>
.cleanup-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1200;
  background-color: rgba(17, 24, 22, 0.58);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.cleanup-card {
  width: 100%;
  max-width: 440px;
  max-height: 86vh;
  background-color: #FFFFFF;
  border-radius: 16px;
  padding: 16px;
  box-shadow: 0 14px 34px rgba(17, 24, 22, 0.24);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.cleanup-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.cleanup-title {
  display: block;
  font-size: 16px;
  font-weight: 800;
  color: var(--text-main);
}

.cleanup-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.select-all-link {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  padding: 3px 8px;
  border-radius: 999px;
  background-color: var(--color-primary-soft);
  flex-shrink: 0;
  cursor: pointer;
}

.cleanup-empty {
  padding: 24px 8px;
  text-align: center;
}

.cleanup-empty-text {
  font-size: 13px;
  color: var(--text-secondary);
}

.cleanup-list {
  max-height: 300px;
  display: flex;
  flex-direction: column;
}

.cleanup-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 10px;
  border: 1px solid #E5ECE9;
  background-color: #F9FBFA;
  margin-bottom: 8px;
  cursor: pointer;
}

.cleanup-row.is-checked {
  border-color: #F5B8B8;
  background-color: #FFF7F7;
}

.cleanup-check {
  width: 18px;
  height: 18px;
  border-radius: 5px;
  border: 1.5px solid #B8C7C2;
  background-color: #FFFFFF;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.cleanup-check.is-checked {
  background-color: #C62828;
  border-color: #C62828;
}

.cleanup-check-mark {
  font-size: 11px;
  font-weight: 800;
  color: #FFFFFF;
  line-height: 1;
}

.cleanup-thumb {
  width: 38px;
  height: 38px;
  border-radius: 8px;
  flex-shrink: 0;
}

.cleanup-info {
  flex: 1;
  min-width: 0;
}

.cleanup-name-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}

.cleanup-name {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.cleanup-opened-tag {
  font-size: 10px;
  font-weight: 700;
  color: #B45309;
  background-color: #FEF3C7;
  padding: 1px 6px;
  border-radius: 999px;
}

.cleanup-meta {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.cleanup-exp-pill {
  font-size: 10px;
  font-weight: 700;
  color: #B91C1C;
  background-color: #FDECEC;
  padding: 2px 7px;
  border-radius: 999px;
  flex-shrink: 0;
}

.note-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.note-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.note-input {
  width: 100%;
  height: 36px;
  background-color: #F6F9F8;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 10px;
  font-size: 13px;
  color: var(--text-main);
}

.cleanup-footer {
  display: flex;
  gap: 8px;
  margin-top: 4px;
}

.cleanup-btn {
  flex: 1;
  height: 40px;
  line-height: 38px;
  font-size: 13px;
}
</style>
