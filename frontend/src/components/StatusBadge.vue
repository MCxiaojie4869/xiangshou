<script setup lang="ts">
import { computed } from "vue";
import type { ExpiryStatus } from "@/api/types";
import { STATUS_META } from "@/utils/format";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const props = withDefaults(
  defineProps<{
    status: ExpiryStatus;
    size?: "sm" | "md";
  }>(),
  {
    size: "md",
  },
);

const meta = computed(() => STATUS_META[props.status] || STATUS_META.EMPTY);
</script>

<template>
  <view class="status-badge" :class="[meta.badgeClass, `size-${size}`]">
    <text class="badge-dot" />
    <text class="badge-text">{{ meta.label }}</text>
  </view>
</template>

<style scoped>
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border-radius: 999px;
  font-weight: 600;
  white-space: nowrap;
}

.size-md {
  padding: 3px 10px;
  font-size: 12px;
}

.size-sm {
  padding: 2px 8px;
  font-size: 11px;
}

.badge-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background-color: currentColor;
}

.badge-safe {
  color: var(--status-safe);
  background-color: var(--status-safe-bg);
}

.badge-warning {
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
}

.badge-urgent {
  color: var(--status-urgent);
  background-color: var(--status-urgent-bg);
}

.badge-expired {
  color: var(--status-expired);
  background-color: var(--status-expired-bg);
  border: 1px solid #F3B7B7;
}

.badge-empty {
  color: var(--status-empty);
  background-color: var(--status-empty-bg);
}
</style>
