<script setup lang="ts">
import { ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import {
  getSchedulerStatusApi,
  refreshExpiryStatusApi,
} from "@/api/recognize";
import type { SchedulerStatusOut } from "@/api/types";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const medicineStore = useMedicineStore();

const ready = ref(false);
const schedulerStatus = ref<SchedulerStatusOut | null>(null);
const refreshingExpiry = ref(false);
const lastRefreshTip = ref("");

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  ready.value = true;
  schedulerStatus.value = await getSchedulerStatusApi().catch(() => null);
});

async function handleManualRefreshExpiry(): Promise<void> {
  refreshingExpiry.value = true;
  try {
    const res = await refreshExpiryStatusApi();
    lastRefreshTip.value = `已扫描 ${res.scanned_batches} 个批次，更新 ${res.updated_batches} 个状态（${res.refreshed_at}）`;
    await Promise.all([
      medicineStore.fetchDashboard(),
      getSchedulerStatusApi()
        .then((s) => {
          schedulerStatus.value = s;
        })
        .catch(() => undefined),
    ]);
    uni.showToast({
      title: `刷新完成：扫描 ${res.scanned_batches} 批`,
      icon: "success",
    });
  } catch {
    // handled in wrapper
  } finally {
    refreshingExpiry.value = false;
  }
}

function handleClearCache(): void {
  medicineStore.clearState();
  uni.showToast({
    title: "已刷新本地药箱缓存",
    icon: "success",
  });
}

function navigateTo(url: string): void {
  uni.navigateTo({ url });
}

function goBackHub(): void {
  uni.navigateBack({
    fail: () => {
      uni.reLaunch({ url: "/pages/family/index" });
    },
  });
}
</script>

<template>
  <view v-if="ready" class="page-shell settings-page">
    <view class="nav-back-row" @click="goBackHub">
      <text class="nav-back-text">‹ 返回我的与家庭</text>
      <text class="nav-ver-text">箱守 v0.4.0</text>
    </view>

    <!-- 医疗免责声明卡片 -->
    <view class="xs-fade-up" style="margin-bottom: 12px">
      <MedicalDisclaimer variant="card" />
    </view>

    <!-- 账号与资料快捷管理 -->
    <view class="card sec-card xs-fade-up" style="animation-delay: 40ms">
      <text class="section-title">常用中心入口</text>
      <view
        class="menu-row xs-pressable"
        @click="navigateTo('/pages/profile/index')"
      >
        <view>
          <text class="menu-name">个人资料</text>
          <text class="menu-desc">头像、昵称、家庭称谓与个人简介</text>
        </view>
        <text class="menu-arrow">前往 ›</text>
      </view>
      <view class="divider" />
      <view
        class="menu-row xs-pressable"
        @click="navigateTo('/pages/health-profiles/index')"
      >
        <view>
          <text class="menu-name">家庭健康档案</text>
          <text class="menu-desc">药物过敏史、慢病记录与老人儿童代管成员</text>
        </view>
        <text class="menu-arrow">前往 ›</text>
      </view>
      <view class="divider" />
      <view
        class="menu-row xs-pressable"
        @click="navigateTo('/pages/security/index')"
      >
        <view>
          <text class="menu-name">账号与安全中心</text>
          <text class="menu-desc">绑定手机/邮箱、修改密码、登录日志与账号注销</text>
        </view>
        <text class="menu-arrow">前往 ›</text>
      </view>
    </view>

    <!-- 系统运行与效期定时预警引擎 -->
    <view class="card sec-card xs-fade-up" style="animation-delay: 80ms">
      <view class="section-top">
        <text class="section-title" style="margin-bottom: 0">效期定时预警引擎</text>
        <text
          class="sched-pill"
          :class="{ 'is-running': schedulerStatus?.running }"
        >
          {{ schedulerStatus?.running ? "定时运行中" : "后台待命" }}
        </text>
      </view>
      <text class="sched-desc">
        调度周期：{{ schedulerStatus?.schedule || "每日 00:05" }} 自动全库扫描并同步批次预警等级
      </text>
      <text v-if="lastRefreshTip" class="sched-tip">{{ lastRefreshTip }}</text>
      <button
        class="btn-outline sched-btn xs-pressable"
        :disabled="refreshingExpiry"
        @click="handleManualRefreshExpiry"
      >
        {{ refreshingExpiry ? "扫描中..." : "立即扫描刷新全库效期" }}
      </button>
    </view>

    <!-- 更多设置扩展区（预留后续长辈模式、通知偏好、数据导出等） -->
    <view class="card sec-card xs-fade-up" style="animation-delay: 120ms">
      <view class="section-top">
        <text class="section-title" style="margin-bottom: 0">更多功能设置（扩展预留）</text>
        <text class="soon-pill">敬请期待</text>
      </view>
      <text class="sched-desc">
        后续版本可按需在此拓展：长辈关怀大字模式、临期提醒偏好、AI 模型偏好与家庭库存导出。
      </text>

      <view class="menu-row xs-pressable" @click="handleClearCache">
        <view>
          <text class="menu-name">刷新本地缓存数据</text>
          <text class="menu-desc">清空内存中的筛选状态缓存并重新拉取云端数据</text>
        </view>
        <text class="menu-arrow">清理 ›</text>
      </view>
    </view>
  </view>
</template>

<style scoped>
.settings-page {
  padding-bottom: 36px;
}

.nav-back-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
  cursor: pointer;
}

.nav-back-text {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.nav-ver-text {
  font-size: 12px;
  color: var(--text-muted);
}

.sec-card {
  margin-bottom: 12px;
}

.section-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.section-title {
  display: block;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 8px;
}

.menu-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 0;
  cursor: pointer;
}

.menu-name {
  display: block;
  font-size: 14px;
  font-weight: 600;
  color: var(--text-main);
}

.menu-desc {
  display: block;
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 2px;
}

.menu-arrow {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  flex-shrink: 0;
}

.divider {
  height: 1px;
  background-color: #EDF3F0;
  margin: 8px 0;
}

.sched-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background-color: #EEF3F1;
  color: var(--text-secondary);
}

.sched-pill.is-running {
  background-color: var(--status-safe-bg);
  color: var(--status-safe);
}

.soon-pill {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background-color: var(--color-primary-soft);
  color: var(--color-primary-dark);
}

.sched-desc {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 8px;
}

.sched-tip {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 6px 10px;
  border-radius: 8px;
  margin-bottom: 8px;
}

.sched-btn {
  width: 100%;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
}
</style>
