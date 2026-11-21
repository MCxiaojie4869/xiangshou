<script setup lang="ts">
import type { CatalogCandidateOut } from "@/api/types";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

defineProps<{
  candidates: CatalogCandidateOut[];
  selectedId: number | null;
}>();

const emit = defineEmits<{
  (e: "select", candidate: CatalogCandidateOut): void;
}>();

function formatMatchScore(candidate: CatalogCandidateOut): string {
  if (candidate.score >= 99) return "精确匹配";
  return `相似度 ${Math.round(candidate.score)}%`;
}
</script>

<template>
  <view v-if="candidates.length > 0" class="candidate-wrap">
    <view class="candidate-header">
      <text class="candidate-title">标准药品库 Top-3 候选词条</text>
      <text class="candidate-sub">点击标签可一键纠偏覆盖药品属性</text>
    </view>

    <view class="candidate-list">
      <view
        v-for="item in candidates"
        :key="item.id"
        class="candidate-card"
        :class="{ 'is-selected': item.id === selectedId }"
        @click="emit('select', item)"
      >
        <view class="candidate-top">
          <text class="candidate-name">{{ item.name }}</text>
          <text class="score-pill">{{ formatMatchScore(item) }}</text>
        </view>
        <view class="candidate-meta">
          <text class="meta-chip">{{ item.category }}</text>
          <text class="meta-chip">{{ item.target_group }}</text>
          <text class="meta-chip">默认单位：{{ item.default_unit }}</text>
          <text v-if="item.default_open_shelf_days" class="meta-chip shelf-chip">
            开封有效 {{ item.default_open_shelf_days }} 天
          </text>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.candidate-wrap {
  margin-bottom: 12px;
}

.candidate-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.candidate-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.candidate-sub {
  font-size: 11px;
  color: var(--text-muted);
}

.candidate-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.candidate-card {
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 10px;
  padding: 10px 12px;
  cursor: pointer;
}

.candidate-card.is-selected {
  border-color: var(--color-primary);
  background-color: #F2FAF8;
  box-shadow: 0 0 0 1px var(--color-primary);
}

.candidate-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}

.candidate-name {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.score-pill {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
  flex-shrink: 0;
}

.candidate-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.meta-chip {
  font-size: 11px;
  color: var(--text-secondary);
  background-color: #EEF3F1;
  padding: 2px 7px;
  border-radius: 6px;
}

.shelf-chip {
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
  font-weight: 600;
}
</style>
