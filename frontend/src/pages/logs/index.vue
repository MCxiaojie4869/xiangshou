<script setup lang="ts">
import { ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { listUsageLogsApi } from "@/api/logs";
import type { ActionType, UsageLogOut } from "@/api/types";
import BottomNav from "@/components/BottomNav.vue";
import EmptyState from "@/components/EmptyState.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUserStore } from "@/stores/user";
import { ACTION_META, formatDateTime, formatQty } from "@/utils/format";

const userStore = useUserStore();
const medicineStore = useMedicineStore();

const ready = ref(false);
const loading = ref(false);
const activeAction = ref<string>("");
const logs = ref<UsageLogOut[]>([]);
const total = ref(0);
const pageSize = 20;

const filterTabs = [
  { key: "", label: "全部" },
  { key: "IN", label: "入库" },
  { key: "OUT_FEFO", label: "用药取用" },
  { key: "OPEN", label: "标记开封" },
  { key: "DISCARD", label: "清理台账" },
];

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  ready.value = true;
  await Promise.all([loadLogs(true), medicineStore.fetchDashboard()]);
});

async function loadLogs(reset = false): Promise<void> {
  loading.value = true;
  const offset = reset ? 0 : logs.value.length;
  try {
    const res = await listUsageLogsApi({
      action_type: activeAction.value || undefined,
      limit: pageSize,
      offset,
    });
    total.value = res.total;
    if (reset) {
      logs.value = res.items;
    } else {
      logs.value = [...logs.value, ...res.items];
    }
  } finally {
    loading.value = false;
  }
}

function selectAction(key: string): void {
  if (activeAction.value === key) return;
  activeAction.value = key;
  loadLogs(true);
}

function getActionMeta(action: ActionType) {
  return ACTION_META[action] || { label: action, badgeClass: "action-open" };
}

function formatDeltaText(log: UsageLogOut): string {
  if (log.action_type === "OPEN") {
    return "已开封";
  }
  const sign = log.delta > 0 ? "+" : "";
  return `${sign}${formatQty(log.delta)} ${log.unit || ""}`.trim();
}
</script>

<template>
  <view v-if="ready" class="page-shell">
    <view class="card header-card xs-fade-up">
      <view class="header-top">
        <text class="header-title">家庭药箱操作流水</text>
        <text class="header-total">共 {{ total }} 条记录</text>
      </view>

      <scroll-view class="tab-scroll" scroll-x :show-scrollbar="false">
        <view class="tab-row">
          <text
            v-for="tab in filterTabs"
            :key="tab.key"
            class="tab-chip"
            :class="{ 'is-active': activeAction === tab.key }"
            @click="selectAction(tab.key)"
          >
            {{ tab.label }}
          </text>
        </view>
      </scroll-view>
    </view>

    <view v-if="loading && logs.length === 0" class="loading-box">
      <text class="loading-text">正在加载流水台账...</text>
    </view>

    <EmptyState
      v-else-if="logs.length === 0"
      title="暂无相关操作流水"
      description="入库、FEFO 取用、标记开封与过期清理都会自动记录在此"
    />

    <view v-else class="log-list">
      <view
        v-for="(log, idx) in logs"
        :key="log.id"
        class="card log-card xs-fade-up"
        :style="{ animationDelay: `${Math.min(idx, 10) * 32}ms` }"
      >
        <view class="log-top">
          <view class="log-title-wrap">
            <text class="action-pill" :class="getActionMeta(log.action_type).badgeClass">
              {{ getActionMeta(log.action_type).label }}
            </text>
            <text class="med-name">
              {{ log.medicine_name || "已删除药品" }}
            </text>
          </view>

          <text
            class="delta-text"
            :class="{
              'delta-pos': log.action_type === 'IN',
              'delta-neg': log.action_type === 'OUT_FEFO' || log.action_type === 'DISCARD',
              'delta-open': log.action_type === 'OPEN',
            }"
          >
            {{ formatDeltaText(log) }}
          </text>
        </view>

        <text v-if="log.note" class="log-note">{{ log.note }}</text>

        <view class="log-bottom">
          <text class="log-meta">
            操作人：{{ log.user_nickname }}
            <text v-if="log.patient_name" class="patient-inline-tag">
              · 用药人：{{ log.patient_name }}
            </text>
            <text v-if="log.batch_id"> · 批次 #{{ log.batch_id }}</text>
          </text>
          <text class="log-time">{{ formatDateTime(log.created_at) }}</text>
        </view>
      </view>

      <button
        v-if="logs.length < total"
        class="btn-outline load-more-btn"
        :disabled="loading"
        @click="loadLogs(false)"
      >
        {{ loading ? "加载中..." : `加载更多 (${logs.length}/${total})` }}
      </button>
    </view>

    <BottomNav
      active="logs"
      :restock-count="medicineStore.dashboard?.low_stock_count ?? 0"
    />
  </view>
</template>

<style scoped>
.header-card {
  margin-bottom: 12px;
}

.header-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.header-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.header-total {
  font-size: 12px;
  color: var(--text-muted);
}

.tab-scroll {
  width: 100%;
  white-space: nowrap;
}

.tab-row {
  display: inline-flex;
  flex-wrap: nowrap;
  align-items: center;
  min-width: max-content;
  gap: 6px;
  padding: 2px 2px 2px 0;
}

.tab-chip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  flex-shrink: 0;
  padding: 5px 10px;
  border-radius: 999px;
  background-color: #EEF3F1;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.25;
  color: var(--text-secondary);
  cursor: pointer;
}

.tab-chip.is-active {
  background-color: var(--color-primary);
  color: #FFFFFF;
}

.loading-box {
  padding: 36px 0;
  text-align: center;
}

.loading-text {
  font-size: 13px;
  color: var(--text-muted);
}

.log-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.log-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.log-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.log-title-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.action-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 6px;
  flex-shrink: 0;
}

.action-in {
  color: var(--status-safe);
  background-color: var(--status-safe-bg);
}

.action-out {
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
}

.action-open {
  color: var(--color-primary-dark);
  background-color: #E3EFEF;
}

.action-discard {
  color: var(--status-urgent);
  background-color: var(--status-urgent-bg);
}

.med-name {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.delta-text {
  font-size: 14px;
  font-weight: 700;
  flex-shrink: 0;
}

.delta-pos {
  color: var(--color-primary);
}

.delta-neg {
  color: var(--status-urgent);
}

.delta-open {
  color: var(--status-warning);
  font-size: 12px;
}

.log-note {
  font-size: 13px;
  color: var(--text-secondary);
}

.log-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 6px;
  border-top: 1px solid #EEF3F1;
}

.log-meta,
.log-time {
  font-size: 11px;
  color: var(--text-muted);
}

.patient-inline-tag {
  color: var(--color-primary-dark);
  font-weight: 600;
}

.load-more-btn {
  width: 100%;
  margin-top: 4px;
}
</style>
