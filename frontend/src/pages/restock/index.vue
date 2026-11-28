<script setup lang="ts">
import { ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import type { RestockItemOut } from "@/api/types";
import BottomNav from "@/components/BottomNav.vue";
import EmptyState from "@/components/EmptyState.vue";
import MedicineAvatar from "@/components/MedicineAvatar.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUserStore } from "@/stores/user";
import { formatQty } from "@/utils/format";

const userStore = useUserStore();
const medicineStore = useMedicineStore();

const ready = ref(false);
const loading = ref(false);

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  ready.value = true;
  loading.value = true;
  try {
    await Promise.all([
      medicineStore.fetchRestockList(),
      medicineStore.fetchDashboard(),
    ]);
  } finally {
    loading.value = false;
  }
});

function goAddBatch(item: RestockItemOut): void {
  uni.navigateTo({
    url: `/pages/medicine-form/index?mode=batch&medId=${item.id}`,
  });
}

function goDetail(item: RestockItemOut): void {
  uni.navigateTo({
    url: `/pages/medicine-detail/index?id=${item.id}`,
  });
}

function goHome(): void {
  uni.reLaunch({ url: "/pages/home/index" });
}
</script>

<template>
  <view v-if="ready" class="page-shell">
    <view class="card summary-card xs-fade-up">
      <view class="summary-top">
        <text class="summary-title">家庭智能补货清单</text>
        <text class="summary-count">
          共 {{ medicineStore.restockList.length }} 种待补货
        </text>
      </view>
      <text class="summary-rule">
        规则：未过期可用余量 ≤ 预设低库存阈值时自动触发提醒
      </text>
    </view>

    <view v-if="loading && medicineStore.restockList.length === 0" class="loading-box">
      <text class="loading-text">正在核对库存...</text>
    </view>

    <EmptyState
      v-else-if="medicineStore.restockList.length === 0"
      title="库存充足，暂无待补货药品"
      description="所有家庭常备药的未过期可用余量均高于预警阈值"
      action-text="返回药箱首页"
      @action="goHome"
    />

    <view v-else class="restock-list">
      <view
        v-for="(item, idx) in medicineStore.restockList"
        :key="item.id"
        class="card restock-card xs-fade-up"
        :class="{ 'is-zero': item.available_qty <= 0 }"
        :style="{ animationDelay: `${Math.min(idx, 8) * 40}ms` }"
      >
        <view class="item-top">
          <view class="item-title-group">
            <MedicineAvatar
              :image-url="item.image_url"
              :category="item.category"
              :pin-count="item.photo_annotations?.length || 0"
              size="md"
            />
            <text class="item-name">{{ item.name }}</text>
          </view>
          <text
            class="stock-pill"
            :class="item.available_qty <= 0 ? 'pill-zero' : 'pill-low'"
          >
            {{ item.available_qty <= 0 ? "可用库存为 0" : "库存偏低" }}
          </text>
        </view>

        <view class="item-tags">
          <text class="meta-tag">{{ item.category }}</text>
          <text class="meta-tag">{{ item.location }}</text>
          <text class="meta-tag">{{ item.target_group }}</text>
        </view>

        <view class="stock-metrics">
          <text class="metric-text">
            当前可用：
            <text class="metric-strong">
              {{ formatQty(item.available_qty) }} {{ item.unit || "" }}
            </text>
          </text>
          <text class="metric-divider">/</text>
          <text class="metric-text">
            预警阈值：{{ item.min_stock }} {{ item.unit || "" }}
          </text>
          <text v-if="item.shortage > 0" class="shortage-text">
            （缺口 {{ formatQty(item.shortage) }}）
          </text>
        </view>

        <view v-if="item.expired_batch_count > 0" class="expired-hint">
          <text class="expired-hint-text">
            注意：含 {{ item.expired_batch_count }} 个已过期批次不计入可用余量
          </text>
        </view>

        <view class="item-actions">
          <button class="btn-outline detail-btn xs-pressable" @click="goDetail(item)">
            查看详情
          </button>
          <button class="btn-primary restock-btn xs-pressable" @click="goAddBatch(item)">
            去补录批次
          </button>
        </view>
      </view>
    </view>

    <BottomNav
      active="restock"
      :restock-count="medicineStore.restockList.length"
    />
  </view>
</template>

<style scoped>
.summary-card {
  margin-bottom: 12px;
  background-color: #FFFFFF;
}

.summary-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
}

.summary-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.summary-count {
  font-size: 13px;
  font-weight: 700;
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
  padding: 2px 10px;
  border-radius: 999px;
}

.summary-rule {
  font-size: 12px;
  color: var(--text-secondary);
}

.loading-box {
  padding: 36px 0;
  text-align: center;
}

.loading-text {
  font-size: 13px;
  color: var(--text-muted);
}

.restock-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.restock-card.is-zero {
  border-color: #E8A5A5;
  background-color: #FFFAFA;
}

.item-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.item-title-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.item-name {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stock-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}

.pill-zero {
  color: var(--status-urgent);
  background-color: var(--status-urgent-bg);
}

.pill-low {
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
}

.item-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.meta-tag {
  font-size: 11px;
  color: var(--text-secondary);
  background-color: #EEF3F1;
  padding: 2px 8px;
  border-radius: 6px;
}

.stock-metrics {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}

.metric-text {
  font-size: 13px;
  color: var(--text-secondary);
}

.metric-strong {
  font-weight: 700;
  color: var(--text-main);
}

.metric-divider {
  color: var(--text-muted);
}

.shortage-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-urgent);
}

.expired-hint {
  padding: 6px 10px;
  border-radius: 8px;
  background-color: var(--status-expired-bg);
  margin-bottom: 10px;
}

.expired-hint-text {
  font-size: 12px;
  color: var(--status-expired);
  font-weight: 600;
}

.item-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 8px;
  border-top: 1px solid #E9EFEC;
}

.detail-btn,
.restock-btn {
  height: 34px;
  line-height: 32px;
  font-size: 12px;
  padding: 0 14px;
}
</style>
