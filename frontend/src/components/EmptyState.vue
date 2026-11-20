<script setup lang="ts">
defineProps<{
  title: string;
  description?: string;
  actionText?: string;
}>();

const emit = defineEmits<{
  (e: "action"): void;
}>();
</script>

<template>
  <view class="empty-card">
    <view class="empty-mark">
      <text class="empty-mark-text">+</text>
    </view>
    <text class="empty-title">{{ title }}</text>
    <text v-if="description" class="empty-desc">{{ description }}</text>
    <button
      v-if="actionText"
      class="btn-outline empty-btn"
      @click="emit('action')"
    >
      {{ actionText }}
    </button>
  </view>
</template>

<style scoped>
.empty-card {
  background-color: var(--bg-card);
  border: 1px dashed var(--border-line);
  border-radius: 12px;
  padding: 28px 18px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 8px;
}

.empty-mark {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background-color: var(--color-primary-soft);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 4px;
}

.empty-mark-text {
  font-size: 22px;
  font-weight: 700;
  color: var(--color-primary);
}

.empty-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.empty-desc {
  font-size: 13px;
  color: var(--text-secondary);
}

.empty-btn {
  margin-top: 6px;
  height: 36px;
  line-height: 34px;
  font-size: 13px;
}
</style>
