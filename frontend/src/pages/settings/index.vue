<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { getSystemStatusApi, updateFamilyPreferencesApi } from "@/api/family";
import { refreshExpiryStatusApi } from "@/api/recognize";
import type { SystemStatusOut } from "@/api/types";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import { goHomeFallback, shouldShowHomeFallback } from "@/utils/nav";

const userStore = useUserStore();
const medicineStore = useMedicineStore();
const uiStore = useUiStore();

const WARNING_DAY_OPTIONS = [
  { days: 30, label: "30 天" },
  { days: 60, label: "60 天" },
  { days: 90, label: "90 天（推荐）" },
  { days: 120, label: "120 天" },
];

const ready = ref(false);
const showHomeFallback = ref(false);
const sysStatus = ref<SystemStatusOut | null>(null);
const savingPref = ref(false);
const refreshingExpiry = ref(false);
const lastRefreshTip = ref("");

const currentWarningDays = computed(() => sysStatus.value?.warning_days ?? 90);
const currentUrgentDays = computed(() => sysStatus.value?.urgent_days ?? 30);

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  showHomeFallback.value = shouldShowHomeFallback();
  ready.value = true;
  await loadSystemStatus();
});

async function loadSystemStatus(): Promise<void> {
  try {
    sysStatus.value = await getSystemStatusApi();
  } catch {
    // non-blocking telemetry fallback
  }
}

function handleToggleCareMode(): void {
  uiStore.toggleCareMode();
  uni.showToast({
    title: uiStore.careMode ? "已开启长辈关怀大字模式" : "已切回标准清晰版",
    icon: "none",
  });
}

async function selectWarningDays(days: number): Promise<void> {
  if (savingPref.value || days === currentWarningDays.value) return;
  savingPref.value = true;
  try {
    sysStatus.value = await updateFamilyPreferencesApi(days);
    await medicineStore.fetchDashboard();
    uni.showToast({
      title: `已调整为提前 ${days} 天临期预警`,
      icon: "success",
    });
  } catch {
    // error toast handled by request wrapper
  } finally {
    savingPref.value = false;
  }
}

async function handleManualRefreshExpiry(): Promise<void> {
  refreshingExpiry.value = true;
  try {
    const res = await refreshExpiryStatusApi();
    lastRefreshTip.value = `已扫描 ${res.scanned_batches} 个批次，更新 ${res.updated_batches} 个状态（${res.refreshed_at}）`;
    await Promise.all([medicineStore.fetchDashboard(), loadSystemStatus()]);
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
</script>

<template>
  <view
    v-if="ready"
    class="page-shell settings-page"
    :class="{ 'is-care-mode': uiStore.careMode }"
  >
    <view class="nav-back-row">
      <text
        v-if="showHomeFallback"
        class="nav-back-text"
        @click="goHomeFallback('/pages/family/index')"
      >
        ⌂ 返回我的与家庭
      </text>
      <text v-else class="nav-sub-caption">适老关怀、效期提醒与 AI 引擎设置</text>
      <text class="nav-ver-text">
        箱守 v{{ sysStatus?.app_version || "0.5.0" }}
      </text>
    </view>

    <!-- 1. 长辈关怀大字模式开关 -->
    <view class="card sec-card xs-fade-up">
      <view class="section-top">
        <view class="care-title-group">
          <text class="care-badge">适老关怀</text>
          <text class="section-title" style="margin-bottom: 0">
            长辈关怀大字模式
          </text>
        </view>
        <view
          class="switch-pill xs-pressable"
          :class="{ 'is-on': uiStore.careMode }"
          data-testid="settings-care-toggle"
          @click="handleToggleCareMode"
        >
          <text class="switch-pill-text">
            {{ uiStore.careMode ? "已开启 · 点击切回" : "未开启 · 点击开启" }}
          </text>
        </view>
      </view>
      <text class="sched-desc" style="margin-bottom: 0">
        开启后与首页实时联动：放大关键药名与操作按钮，首页精简为「拍照、问药、打卡、急救卡」四大核心入口。
      </text>
    </view>

    <!-- 2. 效期临期预警天数偏好（全家庭同步并实时重算） -->
    <view class="card sec-card xs-fade-up" style="animation-delay: 40ms">
      <view class="section-top">
        <text class="section-title" style="margin-bottom: 0">
          效期临期预警天数偏好
        </text>
        <text class="pref-pill">{{ currentWarningDays }} 天窗口</text>
      </view>
      <text class="rule-line">
        当前规则：≤ {{ currentUrgentDays }} 天标为紧急预警，≤ {{ currentWarningDays }} 天标为临期关注（全家庭同步生效）
      </text>
      <view class="day-chip-grid">
        <view
          v-for="opt in WARNING_DAY_OPTIONS"
          :key="opt.days"
          class="day-chip xs-pressable"
          :class="{ 'is-selected': currentWarningDays === opt.days }"
          :data-warning-days="opt.days"
          @click="selectWarningDays(opt.days)"
        >
          <text class="day-chip-text">{{ opt.label }}</text>
        </view>
      </view>
    </view>

    <!-- 3. 系统架构与 AI 引擎运行态卡片 -->
    <view class="card sec-card xs-fade-up" style="animation-delay: 80ms">
      <view class="section-top">
        <text class="section-title" style="margin-bottom: 0">
          系统引擎与架构运行态
        </text>
        <text
          class="sched-pill"
          :class="{ 'is-running': sysStatus?.scheduler_running }"
        >
          {{ sysStatus?.scheduler_running ? "定时巡检运行中" : "后台待命" }}
        </text>
      </view>

      <view class="telemetry-grid">
        <view class="telemetry-item">
          <text class="tele-label">AI 识药流水线</text>
          <text class="tele-value">
            {{ sysStatus?.ai_pipeline_label || "双模型防幻觉流水线" }}
          </text>
          <text class="tele-sub">
            {{ sysStatus?.vision_model || "qwen-vl-ocr" }} + {{ sysStatus?.reasoning_model || "deepseek-flash" }}
          </text>
        </view>

        <view class="telemetry-item">
          <text class="tele-label">标准药库 / 实物建档</text>
          <text class="tele-value">
            {{ sysStatus?.catalog_count ?? 150 }} 条标准药品
          </text>
          <text class="tele-sub">
            本家庭实物照覆盖 {{ sysStatus?.family_photo_count ?? 0 }}/{{ sysStatus?.family_medicine_count ?? 0 }} 种
          </text>
        </view>
      </view>

      <text class="sched-desc">
        巡检调度：{{ sysStatus?.scheduler_schedule || "每日 00:05" }} 自动全库扫描并同步批次预警等级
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

    <!-- 4. 快捷管理入口 -->
    <view class="card sec-card xs-fade-up" style="animation-delay: 120ms">
      <text class="section-title">常用中心与维护</text>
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
      <view class="divider" />
      <view class="menu-row xs-pressable" @click="handleClearCache">
        <view>
          <text class="menu-name">刷新本地缓存数据</text>
          <text class="menu-desc">清空内存筛选状态缓存并重新拉取云端数据</text>
        </view>
        <text class="menu-arrow">清理 ›</text>
      </view>
    </view>

    <!-- 5. 完整医疗免责声明与版本信息 -->
    <view class="xs-fade-up" style="animation-delay: 150ms">
      <MedicalDisclaimer variant="card" />
      <text class="about-footer">
        箱守（XiangShou）家庭智能药箱管理系统 · 版本 v{{ sysStatus?.app_version || "0.5.0" }}
      </text>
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
}

.nav-back-text {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
  cursor: pointer;
}

.nav-ver-text {
  font-size: 12px;
  color: var(--text-muted);
}

.nav-sub-caption {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.sec-card {
  margin-bottom: 12px;
}

.section-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.care-title-group {
  display: flex;
  align-items: center;
  gap: 6px;
}

.care-badge {
  font-size: 10px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 2px 7px;
  border-radius: 999px;
}

.section-title {
  display: block;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 8px;
}

.switch-pill {
  padding: 5px 11px;
  border-radius: 999px;
  background-color: #EEF3F1;
  border: 1px solid #C8DDD7;
  cursor: pointer;
  flex-shrink: 0;
}

.switch-pill.is-on {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
}

.switch-pill-text {
  font-size: 11px;
  font-weight: 700;
  color: var(--text-secondary);
}

.switch-pill.is-on .switch-pill-text {
  color: #FFFFFF;
}

.pref-pill {
  font-size: 11px;
  font-weight: 800;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
  flex-shrink: 0;
}

.rule-line {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.45;
  margin-bottom: 10px;
}

.day-chip-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

.day-chip {
  text-align: center;
  padding: 8px 10px;
  border-radius: 10px;
  background-color: #F6F9F8;
  border: 1px solid #DCE8E4;
  cursor: pointer;
}

.day-chip.is-selected {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
}

.day-chip-text {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-main);
}

.day-chip.is-selected .day-chip-text {
  color: #FFFFFF;
}

.telemetry-grid {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 10px;
}

.telemetry-item {
  background-color: #F6FBF9;
  border: 1px solid #DCEEE8;
  border-radius: 10px;
  padding: 8px 10px;
}

.tele-label {
  display: block;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
}

.tele-value {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
  margin-top: 2px;
}

.tele-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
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

.about-footer {
  display: block;
  text-align: center;
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 10px;
}

.is-care-mode .section-title,
.is-care-mode .menu-name {
  font-size: 17px;
}

.is-care-mode .sched-desc,
.is-care-mode .rule-line,
.is-care-mode .day-chip-text {
  font-size: 14px;
}
</style>
