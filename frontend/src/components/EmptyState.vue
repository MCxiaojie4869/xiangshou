<script setup lang="ts">
defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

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
  <view class="empty-card xs-fade-up">
    <view class="empty-mark">
      <image src="/static/icons/tab-home-active.png" class="empty-icon" mode="aspectFit" />
    </view>
    <text class="empty-title">{{ title }}</text>
    <text v-if="description" class="empty-desc">{{ description }}</text>
    <button
      v-if="actionText"
      class="btn-outline empty-btn xs-pressable"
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
  border-radius: 14px;
  padding: 28px 18px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 8px;
}

.empty-mark {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  background-color: var(--color-primary-soft);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 4px;
}

.empty-icon {
  width: 30px;
  height: 30px;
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
