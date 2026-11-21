<script setup lang="ts">
import { computed } from "vue";
import type { BatchOut } from "@/api/types";
import StatusBadge from "@/components/StatusBadge.vue";
import { formatQty, formatRemainingText } from "@/utils/format";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const props = defineProps<{
  batch: BatchOut;
  index: number;
  isNextFefo?: boolean;
}>();

const emit = defineEmits<{
  (e: "open", batch: BatchOut): void;
  (e: "discard", batch: BatchOut): void;
}>();

const isDepleted = computed(() => props.batch.qty <= 0);
const isExpired = computed(() => props.batch.status === "EXPIRED");
const isOpened = computed(
  () => Boolean(props.batch.opened_at && props.batch.open_shelf_days),
);
const displayStatus = computed(() =>
  isDepleted.value ? "EMPTY" : props.batch.status,
);
const remainingText = computed(() =>
  formatRemainingText(props.batch.remaining_days),
);
</script>

<template>
  <view
    class="batch-card xs-fade-up"
    :class="{
      'is-depleted': isDepleted,
      'is-expired': !isDepleted && isExpired,
      'is-urgent': !isDepleted && batch.status === 'URGENT',
    }"
    :style="{ animationDelay: `${Math.min(index, 8) * 45}ms` }"
  >
    <view class="batch-top">
      <view class="batch-title-row">
        <text class="batch-tag">批次 #{{ batch.id }}</text>
        <text
          v-if="isNextFefo && !isDepleted && !isExpired"
          class="fefo-pill"
        >
          优先取用
        </text>
      </view>
      <view class="batch-right">
        <text class="batch-qty">
          {{ formatQty(batch.qty) }} {{ batch.unit }}
        </text>
        <StatusBadge :status="displayStatus" size="sm" />
      </view>
    </view>

    <view class="expiry-block">
      <text class="expiry-line">包装效期：{{ batch.expire_date }}</text>

      <view v-if="isOpened" class="opened-highlight">
        <text class="opened-meta">
          已开封（{{ batch.opened_at }} · 开封后有效 {{ batch.open_shelf_days }} 天）
        </text>
        <text class="effective-strong">
          有效截止日：{{ batch.effective_expire_date }}（{{ remainingText }}）
        </text>
      </view>

      <text v-else class="effective-line">
        有效截止日：{{ batch.effective_expire_date }}（{{ remainingText }}）
      </text>
    </view>

    <view v-if="isExpired && !isDepleted" class="expired-banner">
      <text class="expired-banner-text">
        该批次已过期，系统已锁定禁止取用，请尽快执行过期清理
      </text>
    </view>

    <view class="batch-actions">
      <text v-if="isDepleted" class="depleted-note">该批次库存已清零</text>
      <template v-else>
        <button
          v-if="!isExpired"
          class="action-btn action-open-btn xs-pressable"
          @click="emit('open', batch)"
        >
          {{ isOpened ? "修改开封" : "标记开封" }}
        </button>
        <button
          class="action-btn action-discard-btn xs-pressable"
          @click="emit('discard', batch)"
        >
          {{ isExpired ? "过期清理" : "废弃清理" }}
        </button>
      </template>
    </view>
  </view>
</template>

<style scoped>
.batch-card {
  background-color: var(--bg-card);
  border: 1px solid var(--border-line);
  border-radius: 12px;
  padding: 12px 14px;
  margin-bottom: 10px;
}

.batch-card.is-expired {
  border-color: #E8A5A5;
  background-color: #FFFAFA;
}

.batch-card.is-urgent {
  border-color: #E7B8B8;
}

.batch-card.is-depleted {
  opacity: 0.72;
  background-color: #FAFBFB;
}

.batch-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.batch-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.batch-tag {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.fefo-pill {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 7px;
  border-radius: 6px;
}

.batch-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.batch-qty {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.expiry-block {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.expiry-line {
  font-size: 12px;
  color: var(--text-secondary);
}

.effective-line {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-main);
}

.opened-highlight {
  margin-top: 4px;
  padding: 8px 10px;
  border-radius: 8px;
  background-color: #FEF7E6;
  border: 1px solid #F3D19E;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.opened-meta {
  font-size: 12px;
  color: var(--status-warning);
  font-weight: 600;
}

.effective-strong {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.expired-banner {
  margin-top: 8px;
  padding: 7px 10px;
  border-radius: 8px;
  background-color: var(--status-expired-bg);
}

.expired-banner-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-expired);
}

.batch-actions {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid #E9EFEC;
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 8px;
}

.depleted-note {
  font-size: 12px;
  color: var(--text-muted);
}

.action-btn {
  margin: 0;
  height: 32px;
  line-height: 30px;
  padding: 0 12px;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 600;
}

.action-open-btn {
  background-color: #FFFBEB;
  color: var(--status-warning);
  border: 1px solid #F0C37B;
}

.action-discard-btn {
  background-color: #FFFFFF;
  color: var(--status-urgent);
  border: 1px solid #E5A9A9;
}
</style>
