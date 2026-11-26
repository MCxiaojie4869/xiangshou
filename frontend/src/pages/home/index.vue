<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { lookupBarcodeApi } from "@/api/catalog";
import { listMedicinesApi } from "@/api/medicine";
import { checkinPlanApi, getTodayPlansApi } from "@/api/plans";
import { resolveMediaUrl } from "@/api/request";
import type { MedicineListItem, MedicationPlanOut, TodayPlansSummaryOut } from "@/api/types";
import BatchCleanupModal from "@/components/BatchCleanupModal.vue";
import BottomNav from "@/components/BottomNav.vue";
import EmptyState from "@/components/EmptyState.vue";
import LocationPhotoModal from "@/components/LocationPhotoModal.vue";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import MedicinePhotoAnnotator from "@/components/MedicinePhotoAnnotator.vue";
import OnboardingGuideCard from "@/components/OnboardingGuideCard.vue";
import SafetyGuideModal from "@/components/SafetyGuideModal.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useRecognizeStore } from "@/stores/recognize";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import { TARGET_GROUPS, formatQty, formatRemainingText } from "@/utils/format";
import { getCategoryIcon } from "@/utils/safetyGuides";

const userStore = useUserStore();
const medicineStore = useMedicineStore();
const recognizeStore = useRecognizeStore();
const uiStore = useUiStore();

const ready = ref(false);
const currentSlide = ref(0);
const noticeSourceMedicines = ref<MedicineListItem[]>([]);
const todayPlansSummary = ref<TodayPlansSummaryOut | null>(null);
const checkingPlanId = ref<number | null>(null);
const confirmCheckinPlan = ref<MedicationPlanOut | null>(null);
const showCleanupModal = ref(false);
const showLocationModal = ref(false);
let searchTimer: ReturnType<typeof setTimeout> | null = null;

const displayHomePlans = computed<MedicationPlanOut[]>(() =>
  (todayPlansSummary.value?.plans || [])
    .filter((p) => p.can_checkin)
    .slice(0, 2),
);

const careHomePlans = computed<MedicationPlanOut[]>(() =>
  (todayPlansSummary.value?.plans || [])
    .filter((p) => p.can_checkin)
    .slice(0, 3),
);

const actionableTotalCount = computed(
  () =>
    todayPlansSummary.value?.actionable_total ??
    todayPlansSummary.value?.total_active ??
    0,
);

const actionableCompletedCount = computed(
  () =>
    todayPlansSummary.value?.actionable_completed ??
    todayPlansSummary.value?.completed_count ??
    0,
);

const actionablePendingCount = computed(
  () =>
    todayPlansSummary.value?.actionable_pending ??
    todayPlansSummary.value?.pending_count ??
    0,
);

const greetingText = computed(() => {
  const hour = new Date().getHours();
  if (hour < 12) return "上午好";
  if (hour < 18) return "下午好";
  return "晚上好";
});

const avatarChar = computed(() => {
  const nick = userStore.user?.nickname || userStore.user?.username || "箱";
  return nick.slice(0, 1).toUpperCase();
});

const healthScore = computed(() => {
  const dash = medicineStore.dashboard;
  if (!dash || dash.active_batches <= 0) return 100;
  const weighted =
    dash.safe_count * 1.0 +
    dash.warning_count * 0.65 +
    dash.urgent_count * 0.25;
  return Math.max(0, Math.min(100, Math.round((weighted / dash.active_batches) * 100)));
});

const healthHeadline = computed(() => {
  const dash = medicineStore.dashboard;
  if (!dash) return "正在检测药箱效期健康状态";
  if (dash.expired_count > 0 || dash.urgent_count > 0) {
    return `${dash.expired_count} 批已过期 · ${dash.urgent_count} 批紧急预警待关注`;
  }
  if (dash.warning_count > 0) {
    return `${dash.warning_count} 批进入临期关注期，建议优先取用`;
  }
  return "全库效期状态良好，可安心居家备药";
});

interface NoticeItem {
  medId: number;
  name: string;
  label: string;
  tone: "expired" | "urgent" | "warning";
}

const urgentNotices = computed<NoticeItem[]>(() => {
  const list: NoticeItem[] = [];
  for (const med of noticeSourceMedicines.value) {
    if (med.status === "EXPIRED") {
      list.push({
        medId: med.id,
        name: med.name,
        label: `含 ${Math.max(1, med.expired_batch_count)} 个已过期批次待清理`,
        tone: "expired",
      });
    } else if (med.status === "URGENT") {
      list.push({
        medId: med.id,
        name: med.name,
        label: `紧急预警 · ${formatRemainingText(med.nearest_remaining_days)}`,
        tone: "urgent",
      });
    } else if (med.is_low_stock) {
      list.push({
        medId: med.id,
        name: med.name,
        label: `库存偏低（可用 ${formatQty(med.available_qty)} ${med.unit || ""}）`,
        tone: "warning",
      });
    }
    if (list.length >= 6) break;
  }
  return list;
});

const categoryOptions = computed(() => [
  "全部分类",
  ...(medicineStore.dashboard?.categories || []),
]);
const locationOptions = computed(() => [
  "全部位置",
  ...(medicineStore.dashboard?.locations || []),
]);

const categoryIndex = computed(() => {
  if (!medicineStore.category) return 0;
  const idx = categoryOptions.value.indexOf(medicineStore.category);
  return idx >= 0 ? idx : 0;
});

const locationIndex = computed(() => {
  if (!medicineStore.location) return 0;
  const idx = locationOptions.value.indexOf(medicineStore.location);
  return idx >= 0 ? idx : 0;
});

async function loadTodayPlans(): Promise<void> {
  try {
    todayPlansSummary.value = await getTodayPlansApi();
  } catch {
    // ignore transient plan load errors on home
  }
}

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  ready.value = true;
  try {
    await Promise.all([medicineStore.refreshHome(), loadTodayPlans()]);
    if (!medicineStore.hasActiveFilters) {
      noticeSourceMedicines.value = medicineStore.medicines;
    } else {
      noticeSourceMedicines.value = await listMedicinesApi({});
    }
  } catch {
    // error toast handled by request wrapper
  }
});

function handleKeywordInput(): void {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    medicineStore.fetchMedicines();
  }, 300);
}

function clearKeyword(): void {
  medicineStore.keyword = "";
  medicineStore.fetchMedicines();
}

function toggleStatusFilter(status: string): void {
  if (!status) {
    medicineStore.statusFilter = "";
  } else {
    medicineStore.statusFilter =
      medicineStore.statusFilter === status ? "" : status;
  }
  medicineStore.fetchMedicines();
}

function selectTargetGroup(group: string): void {
  medicineStore.targetGroup =
    medicineStore.targetGroup === group ? "" : group;
  medicineStore.fetchMedicines();
}

function onCategoryChange(e: { detail: { value: string | number } }): void {
  const idx = Number(e.detail.value);
  medicineStore.category = idx === 0 ? "" : categoryOptions.value[idx] || "";
  medicineStore.fetchMedicines();
}

function onLocationChange(e: { detail: { value: string | number } }): void {
  const idx = Number(e.detail.value);
  medicineStore.location = idx === 0 ? "" : locationOptions.value[idx] || "";
  medicineStore.fetchMedicines();
}

function handleResetFilters(): void {
  medicineStore.resetFilters();
  medicineStore.fetchMedicines();
}

function onSwiperChange(e: { detail: { current: number } }): void {
  currentSlide.value = Number(e.detail.current || 0);
}

function handleHealthBannerTap(): void {
  goAnalytics();
}

function handleScanQuickAction(): void {
  /* #ifdef H5 */
  recognizeStore.openBarcodeModal();
  /* #endif */

  /* #ifndef H5 */
  uni.scanCode({
    scanType: ["barCode", "qrCode"],
    success: async (res) => {
      const code = (res.result || "").trim();
      if (!code) return;
      try {
        const lookup = await lookupBarcodeApi(code);
        recognizeStore.setBarcodeResult(lookup);
        uni.navigateTo({ url: "/pages/recognize-confirm/index" });
      } catch {
        // handled in request wrapper
      }
    },
    fail: () => {
      recognizeStore.openBarcodeModal();
    },
  });
  /* #endif */
}

function goAddMedicine(): void {
  uni.navigateTo({ url: "/pages/medicine-form/index?mode=create" });
}

function goDetailById(medId: number): void {
  uni.navigateTo({ url: `/pages/medicine-detail/index?id=${medId}` });
}

function goDetail(med: MedicineListItem): void {
  goDetailById(med.id);
}

function goRestock(): void {
  uni.reLaunch({ url: "/pages/restock/index" });
}

function goAiAssistant(tab: "chat" | "safety" | "leaflet" = "chat"): void {
  uni.navigateTo({ url: `/pages/ai-assistant/index?tab=${tab}` });
}

function goFamily(): void {
  uni.reLaunch({ url: "/pages/family/index" });
}

function goFamilySpace(): void {
  uni.navigateTo({ url: "/pages/family-space/index" });
}

function goPlans(): void {
  uni.navigateTo({ url: "/pages/plans/index" });
}

function goEmergencyCard(): void {
  uni.navigateTo({ url: "/pages/emergency-card/index" });
}

function goAnalytics(): void {
  uni.navigateTo({ url: "/pages/analytics/index" });
}

async function handleBatchCleaned(): Promise<void> {
  try {
    await Promise.all([medicineStore.refreshHome(), loadTodayPlans()]);
    if (!medicineStore.hasActiveFilters) {
      noticeSourceMedicines.value = medicineStore.medicines;
    } else {
      noticeSourceMedicines.value = await listMedicinesApi({});
    }
  } catch {
    // error toast handled by request wrapper
  }
}

function handleToggleCareMode(): void {
  uiStore.toggleCareMode();
  uni.showToast({
    title: uiStore.careMode ? "已切至长辈关怀大字版" : "已切回标准清晰版",
    icon: "none",
  });
}

async function submitHomePlanCheckin(
  plan: MedicationPlanOut,
  deductStock: boolean,
): Promise<void> {
  checkingPlanId.value = plan.id;
  try {
    const res = await checkinPlanApi(plan.id, { deduct_stock: deductStock });
    uni.showToast({ title: res.message, icon: "none", duration: 2400 });
    await Promise.all([loadTodayPlans(), medicineStore.refreshHome()]);
  } catch {
    // handled in request wrapper
  } finally {
    checkingPlanId.value = null;
  }
}

function proceedHomePlanCheckin(plan: MedicationPlanOut): void {
  if (plan.medicine_available_qty + 1e-9 < plan.dose_amount) {
    uni.showModal({
      title: "在库余量不足",
      content: `「${plan.medicine_name}」当前未过期余量仅 ${formatQty(plan.medicine_available_qty)} ${plan.medicine_unit || ""}，是否仅记录今天已用药（不扣库存）？`,
      confirmText: "仅记已用药",
      success: (res) => {
        if (res.confirm) {
          submitHomePlanCheckin(plan, false);
        }
      },
    });
    return;
  }
  submitHomePlanCheckin(plan, true);
}

function handleHomePlanCheckin(plan: MedicationPlanOut): void {
  if (!plan.is_active || plan.checked_in_today || !plan.can_checkin) return;
  if (plan.medicine_image_url) {
    confirmCheckinPlan.value = plan;
    return;
  }
  proceedHomePlanCheckin(plan);
}

function confirmCheckinWithPhoto(): void {
  const plan = confirmCheckinPlan.value;
  confirmCheckinPlan.value = null;
  if (plan) {
    proceedHomePlanCheckin(plan);
  }
}

function carePlanBtnText(plan: MedicationPlanOut): string {
  if (checkingPlanId.value === plan.id) return "记录中...";
  return plan.ownership_type === "managed"
    ? "已协助用药（自动扣库存）"
    : "已完成用药（自动扣库存）";
}

function carePlanDoneText(plan: MedicationPlanOut): string {
  if (plan.ownership_type === "managed" && plan.checked_in_by_name) {
    return `今日已由 ${plan.checked_in_by_name} 协助打卡 ✓`;
  }
  return "今日已用药 ✓";
}
</script>

<template>
  <view
    v-if="ready"
    class="home-page"
    :class="{ 'is-care-mode': uiStore.careMode }"
  >
    <!-- Tier 1: 弧形医疗青绿渐变头 -->
    <view class="hero-header">
      <view class="header-top">
        <view class="header-brand-row">
          <view class="header-avatar xs-pressable" @click="goFamily">
            <image
              v-if="userStore.user?.avatar_url"
              :src="userStore.user.avatar_url"
              mode="aspectFill"
              class="header-avatar-img"
            />
            <text v-else class="header-avatar-text">{{ avatarChar }}</text>
          </view>
          <view class="header-left">
            <text class="family-title">
              {{ userStore.user?.family?.name || "家庭智能药箱" }}
            </text>
            <view class="greeting-row">
              <text class="greeting-text">
                {{ greetingText }}，{{ userStore.user?.nickname }}
              </text>
              <text class="role-pill">
                {{ userStore.isAdmin ? "管理员" : "成员" }}
              </text>
            </view>
          </view>
        </view>
        <view class="header-actions">
          <view class="header-care-pill xs-pressable" @click="handleToggleCareMode">
            <text class="manual-pill-text">
              {{ uiStore.careMode ? "标准版" : "关怀版" }}
            </text>
          </view>
          <view class="header-manual-pill xs-pressable" @click="goAddMedicine">
            <text class="manual-pill-text">+ 建档</text>
          </view>
        </view>
      </view>
    </view>

    <!-- 长辈关怀大字模式首页 -->
    <view v-if="uiStore.careMode" class="care-home-body">
      <view class="care-banner-card xs-fade-up">
        <view class="care-banner-left">
          <text class="care-banner-title">长辈关怀大字版</text>
          <text class="care-banner-sub">字号已放大 · 精简操作更省心</text>
        </view>
        <button class="care-exit-btn xs-pressable" @click="handleToggleCareMode">
          切回标准版
        </button>
      </view>

      <!-- 三大核心入口大按钮 -->
      <view class="care-action-grid xs-fade-up">
        <view
          class="care-big-btn care-big-primary xs-pressable"
          @click="recognizeStore.openPhotoModal()"
        >
          <image src="/static/icons/act-camera.png" class="care-big-icon" mode="aspectFit" />
          <text class="care-big-title-white">拍照认药盒</text>
          <text class="care-big-sub-white">拍盒自动录入</text>
        </view>

        <view
          class="care-big-btn xs-pressable"
          @click="goAiAssistant('chat')"
        >
          <image src="/static/icons/act-guide.png" class="care-big-icon" mode="aspectFit" />
          <text class="care-big-title">AI 问怎么用药</text>
          <text class="care-big-sub">查家里有什么药</text>
        </view>

        <view
          class="care-big-btn xs-pressable"
          @click="goPlans"
        >
          <image src="/static/icons/act-bell.png" class="care-big-icon" mode="aspectFit" />
          <text class="care-big-title">今日用药打卡</text>
          <text class="care-big-sub">
            {{
              actionablePendingCount > 0
                ? `还有 ${actionablePendingCount} 项待用药`
                : "管理每日提醒"
            }}
          </text>
        </view>
      </view>

      <!-- 长辈就医速览急救卡快捷入口 -->
      <view
        class="care-er-card xs-fade-up xs-pressable"
        @click="goEmergencyCard"
      >
        <view class="care-er-left">
          <text class="care-er-badge">急诊必备</text>
          <view class="care-er-text-col">
            <text class="care-er-title">打开就医速览急救卡</text>
            <text class="care-er-sub">大字展示过敏史、慢病与近 7 天实际服药记录</text>
          </view>
        </view>
        <text class="care-er-arrow">出示 ›</text>
      </view>

      <!-- 今日用药大字提醒卡 -->
      <view
        v-if="careHomePlans.length > 0"
        class="card care-plan-card xs-fade-up"
      >
        <view class="care-plan-head">
          <text class="care-section-title">
            今日用药提醒（已完成 {{ actionableCompletedCount }}/{{ actionableTotalCount }}）
          </text>
          <text class="care-more-link" @click="goPlans">全部 ›</text>
        </view>

        <view
          v-for="plan in careHomePlans"
          :key="plan.id"
          class="care-plan-item"
          :class="{ 'is-done': plan.checked_in_today }"
        >
          <view class="care-plan-top">
            <text class="care-time-pill">{{ plan.time_slot }}</text>
            <text v-if="plan.patient_name" class="care-patient-pill">
              {{ plan.patient_name }}
            </text>
            <text v-if="plan.ownership_type === 'managed'" class="care-assist-tag">
              代管可协助
            </text>
          </view>
          <text class="care-plan-title">{{ plan.title }}</text>
          <text class="care-plan-meta">
            每次 {{ formatQty(plan.dose_amount) }} {{ plan.dose_unit }} · 放在：{{ plan.medicine_location }}（余 {{ formatQty(plan.medicine_available_qty) }} {{ plan.medicine_unit || plan.dose_unit }}）
          </text>
          <view v-if="plan.checked_in_today" class="care-done-pill">
            <text>{{ carePlanDoneText(plan) }}</text>
          </view>
          <button
            v-else
            class="btn-primary care-checkin-btn xs-pressable"
            :disabled="checkingPlanId === plan.id"
            @click="handleHomePlanCheckin(plan)"
          >
            {{ carePlanBtnText(plan) }}
          </button>
        </view>
      </view>

      <!-- 简化的家庭药箱大字搜索与清单 -->
      <view class="search-bar care-search-bar">
        <image src="/static/icons/act-search.png" class="search-icon" mode="aspectFit" />
        <input
          v-model="medicineStore.keyword"
          class="search-input"
          type="text"
          placeholder="输入药名或存放位置找药..."
          confirm-type="search"
          @input="handleKeywordInput"
          @confirm="medicineStore.fetchMedicines()"
        />
        <text
          v-if="medicineStore.keyword"
          class="search-clear"
          @click="clearKeyword"
        >
          清空
        </text>
        <button class="search-btn xs-pressable" @click="medicineStore.fetchMedicines()">
          找药
        </button>
      </view>

      <EmptyState
        v-if="medicineStore.medicines.length === 0"
        :title="medicineStore.hasActiveFilters ? '没找到这种药' : '药箱里还没有药'"
        :description="medicineStore.hasActiveFilters ? '换个药名试试或点清空' : '点击上方「拍照认药盒」就能添进去'"
        :action-text="medicineStore.hasActiveFilters ? '查看全部药' : '去拍照认药盒'"
        @action="medicineStore.hasActiveFilters ? handleResetFilters() : recognizeStore.openPhotoModal()"
      />

      <view v-else class="med-list">
        <view
          v-for="med in medicineStore.medicines"
          :key="med.id"
          class="card med-card care-med-card xs-pressable"
          :class="`accent-${med.status.toLowerCase()}`"
          @click="goDetail(med)"
        >
          <view class="care-med-top-row">
            <view v-if="med.image_url" class="care-med-thumb-wrap">
              <image
                :src="resolveMediaUrl(med.image_url)"
                mode="aspectFill"
                class="care-med-thumb"
              />
              <text
                v-if="(med.photo_annotations?.length ?? 0) > 0"
                class="thumb-pin-badge"
              >
                📌{{ med.photo_annotations?.length }}
              </text>
            </view>
            <view class="care-med-title-col">
              <view class="med-top">
                <text class="care-med-name">{{ med.name }}</text>
                <StatusBadge :status="med.status" />
              </view>
              <text class="care-med-meta">
                放在：{{ med.location }} · 适用：{{ med.target_group }}
              </text>
            </view>
          </view>

          <view
            v-if="(med.photo_annotations?.length ?? 0) > 0"
            class="med-pin-row"
          >
            <text
              v-for="pin in (med.photo_annotations || []).slice(0, 2)"
              :key="pin.id"
              class="med-pin-chip"
              :class="`pin-tone-${pin.color || 'red'}`"
            >
              📌 {{ pin.label }}
            </text>
          </view>

          <view class="care-med-foot">
            <text class="care-med-qty">
              还有 {{ formatQty(med.available_qty) }} {{ med.unit || "" }}
            </text>
            <text class="care-med-exp">
              {{
                med.nearest_expire_date
                  ? formatRemainingText(med.nearest_remaining_days)
                  : "暂无库存"
              }}
            </text>
          </view>
        </view>
      </view>

      <MedicalDisclaimer variant="compact" />
    </view>

    <!-- 标准清晰模式首页 -->
    <view v-else class="home-body">
      <!-- Tier 2: 智能健康轮播图 -->
      <view class="swiper-shell xs-fade-up">
        <swiper
          class="hero-swiper"
          autoplay
          circular
          :indicator-dots="false"
          :interval="4500"
          :duration="450"
          @change="onSwiperChange"
        >
          <!-- Banner 1: 实时药箱健康度 -->
          <swiper-item @click="handleHealthBannerTap">
            <view class="banner-slide">
              <image src="/static/banners/banner-health.jpg" class="banner-bg" mode="aspectFill" />
              <view class="banner-content banner-light">
                <text class="banner-tag tag-on-dark">药箱实时体检</text>
                <view class="score-row">
                  <text class="banner-title">健康度</text>
                  <text class="score-num">{{ healthScore }}%</text>
                </view>
                <view class="score-bar-track">
                  <view class="score-bar-fill" :style="{ width: `${healthScore}%` }" />
                </view>
                <text class="banner-sub">{{ healthHeadline }}</text>
                <text class="banner-cta cta-on-dark">查看健康报表 →</text>
              </view>
            </view>
          </swiper-item>

          <!-- Banner 2: AI 拍照识药盒 -->
          <swiper-item @click="recognizeStore.openPhotoModal()">
            <view class="banner-slide">
              <image src="/static/banners/banner-ai.jpg" class="banner-bg" mode="aspectFill" />
              <view class="banner-content banner-light">
                <text class="banner-tag tag-on-dark">AI 防错入库</text>
                <text class="banner-title">拍一拍药盒 3 秒建档</text>
                <text class="banner-sub">150 种常备药标准库纠偏 · 杜绝编造效期</text>
                <text class="banner-cta cta-on-dark">立即拍照识药 →</text>
              </view>
            </view>
          </swiper-item>

          <!-- Banner 3: 安全用药科普 -->
          <swiper-item @click="recognizeStore.openSafetyGuide()">
            <view class="banner-slide">
              <image src="/static/banners/banner-expiry.jpg" class="banner-bg" mode="aspectFill" />
              <view class="banner-content banner-dark">
                <text class="banner-tag tag-amber">开封效期折算</text>
                <text class="banner-title-dark">滴眼液开封仅 28 天有效</text>
                <text class="banner-sub-dark">包装效期 ≠ 开封后有效期，及时标记防误用</text>
                <text class="banner-cta cta-on-light">查看安全贴士 →</text>
              </view>
            </view>
          </swiper-item>

          <!-- Banner 4: 家庭共享守护 -->
          <swiper-item @click="goFamilySpace">
            <view class="banner-slide">
              <image src="/static/banners/banner-family.jpg" class="banner-bg" mode="aspectFill" />
              <view class="banner-content banner-dark">
                <text class="banner-tag tag-teal">家庭共享空间</text>
                <text class="banner-title-dark">一人建档 全家共享药箱</text>
                <text class="banner-sub-dark">儿童退烧 · 老人慢病分区管理，同步更新</text>
                <text class="banner-cta cta-on-light">管理家庭成员 →</text>
              </view>
            </view>
          </swiper-item>
        </swiper>

        <view class="swiper-dots">
          <view
            v-for="idx in [0, 1, 2, 3]"
            :key="idx"
            class="swiper-dot"
            :class="{ 'is-active': currentSlide === idx }"
          />
        </view>
      </view>

      <!-- Tier 3: 实时紧急提醒滚播条 -->
      <view
        v-if="urgentNotices.length > 0"
        class="notice-bar xs-fade-up"
        style="animation-delay: 50ms"
      >
        <view class="notice-left">
          <image src="/static/icons/act-bell.png" class="notice-bell" mode="aspectFit" />
          <view class="notice-dot xs-dot-pulse" />
        </view>
        <swiper
          class="notice-swiper"
          vertical
          autoplay
          circular
          :interval="3200"
          :duration="400"
        >
          <swiper-item
            v-for="item in urgentNotices"
            :key="item.medId"
            @click="goDetailById(item.medId)"
          >
            <view class="notice-row">
              <text class="notice-text">
                <text class="notice-med">{{ item.name }}</text> · {{ item.label }}
              </text>
              <text class="notice-arrow">去处理 ›</text>
            </view>
          </swiper-item>
        </swiper>
      </view>

      <!-- Tier 4A: 四宫格图标金刚区 -->
      <view class="quick-grid xs-fade-up" style="animation-delay: 90ms">
        <view class="quick-item xs-pressable" @click="recognizeStore.openPhotoModal()">
          <view class="quick-icon-box box-teal">
            <image src="/static/icons/act-camera.png" class="quick-icon" mode="aspectFit" />
          </view>
          <text class="quick-label">拍照识药</text>
        </view>

        <view class="quick-item xs-pressable" @click="handleScanQuickAction">
          <view class="quick-icon-box box-teal">
            <image src="/static/icons/act-scan.png" class="quick-icon" mode="aspectFit" />
          </view>
          <text class="quick-label">扫码录入</text>
        </view>

        <view class="quick-item xs-pressable" @click="goRestock">
          <view class="quick-icon-box box-amber">
            <image src="/static/icons/act-restock.png" class="quick-icon" mode="aspectFit" />
            <text
              v-if="(medicineStore.dashboard?.low_stock_count ?? 0) > 0"
              class="quick-badge"
            >
              {{ medicineStore.dashboard?.low_stock_count }}
            </text>
          </view>
          <text class="quick-label">补货清单</text>
        </view>

        <view class="quick-item xs-pressable" @click="recognizeStore.openSafetyGuide()">
          <view class="quick-icon-box box-teal">
            <image src="/static/icons/act-guide.png" class="quick-icon" mode="aspectFit" />
          </view>
          <text class="quick-label">用药科普</text>
        </view>
      </view>

      <!-- Tier 4A-1: 急救卡与健康报表双快捷入口 -->
      <view class="innovation-strip xs-fade-up" style="animation-delay: 102ms">
        <view
          class="innovation-chip innovation-chip-er xs-pressable"
          @click="goEmergencyCard"
        >
          <text class="innovation-chip-badge is-er">急救速览</text>
          <text class="innovation-chip-title">就医速览急救卡 ›</text>
        </view>
        <view
          class="innovation-chip innovation-chip-report xs-pressable"
          @click="goAnalytics"
        >
          <text class="innovation-chip-badge is-report">数据洞察</text>
          <text class="innovation-chip-title">效期轴与报表 ›</text>
        </view>
      </view>

      <!-- Tier 4A-2: AI 家庭药箱助手入口卡 -->
      <view
        class="ai-entry-card xs-fade-up xs-pressable"
        style="animation-delay: 115ms"
        @click="goAiAssistant('chat')"
      >
        <view class="ai-entry-head">
          <view class="ai-entry-title-row">
            <text class="ai-badge-chip">AI</text>
            <text class="ai-entry-title">AI 家庭药箱助手</text>
          </view>
          <text class="ai-entry-arrow">进入助手 ›</text>
        </view>
        <text class="ai-entry-desc">
          仅基于本药箱在库药品与家人健康档案解答 · 仅供参考
        </text>
        <view class="ai-pill-row">
          <view
            class="ai-pill ai-pill-primary xs-pressable"
            @click.stop="goAiAssistant('chat')"
          >
            <text class="ai-pill-text-primary">智能问药</text>
          </view>
          <view class="ai-pill xs-pressable" @click.stop="goAiAssistant('safety')">
            <text class="ai-pill-text">联用安全查</text>
          </view>
          <view class="ai-pill xs-pressable" @click.stop="goAiAssistant('leaflet')">
            <text class="ai-pill-text">拍说明书</text>
          </view>
        </view>
      </view>

      <!-- Tier 4A-3: 今日用药打卡 -->
      <view
        class="today-plan-card xs-fade-up"
        style="animation-delay: 122ms"
      >
        <view class="plan-card-head">
          <view class="plan-head-left">
            <text class="plan-card-title">今日用药打卡</text>
            <text
              v-if="actionableTotalCount > 0"
              class="plan-progress-pill"
            >
              已完成 {{ actionableCompletedCount }}/{{ actionableTotalCount }}
            </text>
          </view>
          <text class="plan-manage-link" @click="goPlans">管理计划 ›</text>
        </view>

        <view v-if="displayHomePlans.length > 0" class="home-plan-list">
          <view
            v-for="plan in displayHomePlans"
            :key="plan.id"
            class="home-plan-row"
            @click="goPlans"
          >
            <view class="home-plan-info">
              <view class="home-plan-top">
                <text class="home-plan-slot">{{ plan.time_slot }}</text>
                <text class="home-plan-name">{{ plan.title }}</text>
                <text v-if="plan.patient_name" class="home-plan-patient">
                  {{ plan.patient_name }}
                </text>
              </view>
              <text class="home-plan-sub">
                每次 {{ formatQty(plan.dose_amount) }} {{ plan.dose_unit }} · {{ plan.medicine_location }}
              </text>
            </view>

            <text v-if="plan.checked_in_today" class="home-plan-done">
              {{
                plan.ownership_type === "managed" && plan.checked_in_by_name
                  ? "已协助 ✓"
                  : "已完成 ✓"
              }}
            </text>
            <button
              v-else
              class="btn-primary home-plan-btn xs-pressable"
              :disabled="checkingPlanId === plan.id"
              @click.stop="handleHomePlanCheckin(plan)"
            >
              {{
                checkingPlanId === plan.id
                  ? "..."
                  : plan.ownership_type === "managed"
                    ? "协助打卡"
                    : "用药打卡"
              }}
            </button>
          </view>
        </view>

        <view v-else class="home-plan-empty xs-pressable" @click="goPlans">
          <text class="home-plan-empty-text">
            暂无本人或代管用药计划，点此管理每日用药提醒 ›
          </text>
        </view>
      </view>

      <!-- Tier 4B: 紧凑四色状态条 -->
      <view class="stats-strip xs-fade-up" style="animation-delay: 130ms">
        <view
          class="stat-pill pill-total xs-pressable"
          :class="{ 'is-selected': medicineStore.statusFilter === '' }"
          @click="toggleStatusFilter('')"
        >
          <text class="stat-num">{{ medicineStore.dashboard?.total_medicines ?? 0 }}</text>
          <text class="stat-label">在库种类</text>
        </view>

        <view
          class="stat-pill pill-warning xs-pressable"
          :class="{ 'is-selected': medicineStore.statusFilter === 'WARNING' }"
          @click="toggleStatusFilter('WARNING')"
        >
          <text class="stat-num">{{ medicineStore.dashboard?.warning_count ?? 0 }}</text>
          <text class="stat-label">临期关注</text>
        </view>

        <view
          class="stat-pill pill-urgent xs-pressable"
          :class="{ 'is-selected': medicineStore.statusFilter === 'URGENT' }"
          @click="toggleStatusFilter('URGENT')"
        >
          <text class="stat-num">{{ medicineStore.dashboard?.urgent_count ?? 0 }}</text>
          <text class="stat-label">紧急预警</text>
        </view>

        <view
          class="stat-pill pill-expired xs-pressable"
          :class="{ 'is-selected': medicineStore.statusFilter === 'EXPIRED' }"
          @click="toggleStatusFilter('EXPIRED')"
        >
          <text class="stat-num">{{ medicineStore.dashboard?.expired_count ?? 0 }}</text>
          <text class="stat-label">已过期</text>
        </view>
      </view>

      <!-- 一键批量过期清理快捷条 -->
      <view
        v-if="(medicineStore.dashboard?.expired_count ?? 0) > 0"
        class="expired-cleanup-bar xs-fade-up xs-pressable"
        @click="showCleanupModal = true"
      >
        <text class="expired-cleanup-text">
          ⚠ 当前有 {{ medicineStore.dashboard?.expired_count }} 批已过期药品待清理
        </text>
        <text class="expired-cleanup-btn">一键批量清理 ›</text>
      </view>

      <!-- Tier 5: 搜索栏 + 多维筛选 + 药品卡片列表 -->
      <view class="search-bar xs-fade-up" style="animation-delay: 160ms">
        <image src="/static/icons/act-search.png" class="search-icon" mode="aspectFit" />
        <input
          v-model="medicineStore.keyword"
          class="search-input"
          type="text"
          placeholder="搜索药名 / 69码 / 存放位置..."
          confirm-type="search"
          @input="handleKeywordInput"
          @confirm="medicineStore.fetchMedicines()"
        />
        <text
          v-if="medicineStore.keyword"
          class="search-clear"
          @click="clearKeyword"
        >
          清空
        </text>
        <button class="search-btn xs-pressable" @click="medicineStore.fetchMedicines()">
          搜索
        </button>
      </view>

      <view class="filter-section">
        <scroll-view class="chip-scroll" scroll-x :show-scrollbar="false">
          <view class="chip-row">
            <text
              class="filter-chip"
              :class="{ 'is-active': medicineStore.targetGroup === '' }"
              @click="selectTargetGroup('')"
            >
              全部人群
            </text>
            <text
              v-for="tg in TARGET_GROUPS"
              :key="tg"
              class="filter-chip"
              :class="{ 'is-active': medicineStore.targetGroup === tg }"
              @click="selectTargetGroup(tg)"
            >
              {{ tg }}
            </text>
          </view>
        </scroll-view>

        <view class="picker-row">
          <picker
            mode="selector"
            :range="categoryOptions"
            :value="categoryIndex"
            @change="onCategoryChange"
          >
            <view class="picker-pill">
              <text class="picker-text">
                分类：{{ medicineStore.category || "全部" }} ▾
              </text>
            </view>
          </picker>

          <picker
            mode="selector"
            :range="locationOptions"
            :value="locationIndex"
            @change="onLocationChange"
          >
            <view class="picker-pill">
              <text class="picker-text">
                位置：{{ medicineStore.location || "全部" }} ▾
              </text>
            </view>
          </picker>

          <view
            class="loc-scene-pill xs-pressable"
            @click="showLocationModal = true"
          >
            <text class="loc-scene-text">📍 位置实景</text>
          </view>

          <text
            v-if="medicineStore.hasActiveFilters"
            class="reset-link"
            @click="handleResetFilters"
          >
            重置筛选
          </text>
        </view>
      </view>

      <OnboardingGuideCard
        v-if="!medicineStore.hasActiveFilters && (medicineStore.medicines.length === 0 || !uiStore.onboardingDismissed)"
        :is-empty-cabinet="medicineStore.medicines.length === 0"
        @scan="recognizeStore.openPhotoModal()"
        @guide="recognizeStore.openSafetyGuide()"
        @family="goFamilySpace()"
        @dismiss="uiStore.dismissOnboarding()"
      />

      <view v-if="medicineStore.loading && medicineStore.medicines.length === 0" class="loading-box">
        <text class="loading-text">正在加载药箱库存...</text>
      </view>

      <EmptyState
        v-else-if="medicineStore.medicines.length === 0"
        :title="medicineStore.hasActiveFilters ? '没有符合条件的药品' : '家庭药箱暂无药品'"
        :description="medicineStore.hasActiveFilters ? '可以尝试调整搜索关键词或筛选条件' : '点击下方中间 + 按钮拍照识药或手动录入'"
        :action-text="medicineStore.hasActiveFilters ? '重置全部筛选' : '+ 录入第一种药品'"
        @action="medicineStore.hasActiveFilters ? handleResetFilters() : goAddMedicine()"
      />

      <view v-else class="med-list">
        <view
          v-for="(med, idx) in medicineStore.medicines"
          :key="med.id"
          class="card med-card xs-fade-up xs-pressable"
          :class="`accent-${med.status.toLowerCase()}`"
          :style="{ animationDelay: `${Math.min(idx, 8) * 38}ms` }"
          @click="goDetail(med)"
        >
          <view class="med-top">
            <view class="med-title-group">
              <view v-if="med.image_url" class="med-thumb-box">
                <image
                  :src="resolveMediaUrl(med.image_url)"
                  class="med-thumb-img"
                  mode="aspectFill"
                />
                <text
                  v-if="(med.photo_annotations?.length ?? 0) > 0"
                  class="thumb-pin-badge"
                >
                  📌{{ med.photo_annotations?.length }}
                </text>
              </view>
              <view v-else class="cat-icon-box">
                <image
                  :src="getCategoryIcon(med.category)"
                  class="cat-icon"
                  mode="aspectFit"
                />
              </view>
              <text class="med-name">{{ med.name }}</text>
            </view>
            <StatusBadge :status="med.status" size="sm" />
          </view>

          <view class="med-tags">
            <text class="meta-tag">{{ med.category }}</text>
            <text class="meta-tag">{{ med.location }}</text>
            <text class="meta-tag">{{ med.target_group }}</text>
            <text v-if="med.is_low_stock" class="low-stock-tag">需补货</text>
          </view>

          <view
            v-if="(med.photo_annotations?.length ?? 0) > 0"
            class="med-pin-row"
          >
            <text
              v-for="pin in (med.photo_annotations || []).slice(0, 2)"
              :key="pin.id"
              class="med-pin-chip"
              :class="`pin-tone-${pin.color || 'red'}`"
            >
              📌 {{ pin.label }}
            </text>
          </view>

          <view class="med-bottom">
            <view class="qty-info">
              <text class="qty-label">可用余量：</text>
              <text class="qty-value">
                {{ formatQty(med.available_qty) }} {{ med.unit || "" }}
              </text>
              <text class="batch-count-text">（{{ med.batch_count }} 批）</text>
            </view>

            <view class="expiry-summary">
              <text
                v-if="med.nearest_expire_date"
                class="nearest-text"
                :class="{
                  'text-urgent': med.status === 'URGENT' || med.status === 'EXPIRED',
                  'text-warning': med.status === 'WARNING',
                }"
              >
                {{ med.nearest_expire_date }} ·
                {{ formatRemainingText(med.nearest_remaining_days) }}
              </text>
              <text v-else class="nearest-text">暂无在库批次</text>
            </view>
          </view>

          <view v-if="med.expired_batch_count > 0" class="med-expired-tip">
            <text class="med-expired-tip-text">
              含 {{ med.expired_batch_count }} 个已过期批次待清理
            </text>
          </view>
        </view>
      </view>

      <MedicalDisclaimer variant="compact" />
    </view>

    <!-- 打卡前实物对照确认弹窗 -->
    <view
      v-if="confirmCheckinPlan"
      class="modal-mask checkin-modal-mask xs-mask-in"
      @click="confirmCheckinPlan = null"
    >
      <view class="modal-card checkin-modal-card xs-pop-in" @click.stop>
        <text class="checkin-modal-title">取药实物对照确认</text>
        <text class="checkin-modal-meta">
          {{ confirmCheckinPlan.medicine_name }} · 每次 {{ formatQty(confirmCheckinPlan.dose_amount) }} {{ confirmCheckinPlan.dose_unit }} · {{ confirmCheckinPlan.medicine_location }}
        </text>
        <MedicinePhotoAnnotator
          v-if="confirmCheckinPlan.medicine_image_url"
          :image-url="resolveMediaUrl(confirmCheckinPlan.medicine_image_url)"
          :annotations="confirmCheckinPlan.medicine_photo_annotations || []"
          :compact="true"
          :show-zoom="false"
        />
        <view class="checkin-modal-actions">
          <button
            class="btn-outline checkin-modal-btn"
            @click="confirmCheckinPlan = null"
          >
            取消
          </button>
          <button
            class="btn-primary checkin-modal-btn xs-pressable"
            @click="confirmCheckinWithPhoto"
          >
            确认是这盒药，完成打卡
          </button>
        </view>
      </view>
    </view>

    <SafetyGuideModal />

    <BatchCleanupModal
      :visible="showCleanupModal"
      @close="showCleanupModal = false"
      @cleaned="handleBatchCleaned"
    />

    <LocationPhotoModal
      :visible="showLocationModal"
      :locations="medicineStore.dashboard?.locations || []"
      :initial-location="medicineStore.location"
      @close="showLocationModal = false"
    />

    <BottomNav
      active="home"
      :restock-count="medicineStore.dashboard?.low_stock_count ?? 0"
    />
  </view>
</template>

<style scoped>
.home-page {
  min-height: 100vh;
  background-color: var(--bg-page);
  padding-bottom: 92px;
  padding-bottom: calc(92px + env(safe-area-inset-bottom));
}

.hero-header {
  background: linear-gradient(135deg, #0D7A6F 0%, #149688 100%);
  padding: 16px 16px 42px;
  border-radius: 0 0 22px 22px;
}

.header-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.header-brand-row {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1;
}

.header-avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background-color: rgba(255, 255, 255, 0.22);
  border: 1.5px solid rgba(255, 255, 255, 0.72);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  flex-shrink: 0;
  cursor: pointer;
}

.header-avatar-img {
  width: 100%;
  height: 100%;
  display: block;
  border-radius: 50%;
}

.header-avatar-text {
  font-size: 16px;
  font-weight: 700;
  color: #FFFFFF;
}

.header-left {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  flex: 1;
}

.family-title {
  font-size: 19px;
  font-weight: 700;
  color: #FFFFFF;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.greeting-row {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.greeting-text {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.9);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.role-pill {
  font-size: 10px;
  font-weight: 600;
  color: #FFFFFF;
  background-color: rgba(255, 255, 255, 0.2);
  padding: 1px 7px;
  border-radius: 999px;
  white-space: nowrap;
  flex-shrink: 0;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.header-care-pill,
.header-manual-pill {
  background-color: rgba(255, 255, 255, 0.18);
  border: 1px solid rgba(255, 255, 255, 0.35);
  border-radius: 999px;
  padding: 5px 10px;
  cursor: pointer;
  flex-shrink: 0;
  white-space: nowrap;
}

.header-care-pill {
  background-color: rgba(255, 255, 255, 0.26);
}

.manual-pill-text {
  font-size: 12px;
  font-weight: 600;
  color: #FFFFFF;
}

.home-body {
  padding: 0 14px;
}

.swiper-shell {
  position: relative;
  margin-top: -28px;
  border-radius: 16px;
  overflow: hidden;
  box-shadow: 0 8px 22px rgba(10, 77, 70, 0.14);
  margin-bottom: 12px;
}

.swiper-dots {
  position: absolute;
  bottom: 8px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 5;
  background-color: rgba(17, 24, 22, 0.28);
  padding: 4px 8px;
  border-radius: 999px;
  display: flex;
  align-items: center;
  gap: 5px;
  pointer-events: none;
}

.swiper-dot {
  width: 6px;
  height: 6px;
  border-radius: 999px;
  background-color: rgba(255, 255, 255, 0.55);
  transition: width 0.25s ease, background-color 0.25s ease;
}

.swiper-dot.is-active {
  width: 16px;
  background-color: #FFFFFF;
}

.hero-swiper {
  width: 100%;
  height: 156px;
}

.banner-slide {
  position: relative;
  width: 100%;
  height: 156px;
  overflow: hidden;
  cursor: pointer;
}

.banner-bg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.banner-content {
  position: relative;
  z-index: 2;
  width: 60%;
  height: 100%;
  padding: 14px 14px 20px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 4px;
}

.banner-tag {
  align-self: flex-start;
  font-size: 10px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}

.tag-on-dark {
  background-color: rgba(255, 255, 255, 0.22);
  color: #FFFFFF;
}

.tag-amber {
  background-color: #FEF3C7;
  color: var(--status-warning);
}

.tag-teal {
  background-color: #CCF0EA;
  color: var(--color-primary-dark);
}

.score-row {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.banner-title {
  font-size: 16px;
  font-weight: 700;
  color: #FFFFFF;
  line-height: 1.25;
}

.score-num {
  font-size: 24px;
  font-weight: 800;
  color: #FFFFFF;
  line-height: 1.1;
}

.score-bar-track {
  width: 82%;
  height: 5px;
  border-radius: 999px;
  background-color: rgba(255, 255, 255, 0.28);
  overflow: hidden;
  margin: 2px 0;
}

.score-bar-fill {
  height: 100%;
  background-color: #FFFFFF;
  border-radius: 999px;
  transition: width 0.5s ease;
}

.banner-sub {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.9);
  line-height: 1.35;
}

.banner-title-dark {
  font-size: 16px;
  font-weight: 700;
  color: #0A4D46;
  line-height: 1.25;
}

.banner-sub-dark {
  font-size: 11px;
  color: #3C4D47;
  line-height: 1.35;
}

.banner-cta {
  align-self: flex-start;
  margin-top: 3px;
  font-size: 11px;
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 999px;
}

.cta-on-dark {
  background-color: #FFFFFF;
  color: var(--color-primary-dark);
}

.cta-on-light {
  background-color: var(--color-primary);
  color: #FFFFFF;
}

.notice-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  background-color: #FFFBF2;
  border: 1px solid #F2D3A0;
  border-radius: 10px;
  padding: 0 10px;
  height: 36px;
  margin-bottom: 12px;
}

.notice-left {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.notice-bell {
  width: 16px;
  height: 16px;
}

.notice-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background-color: var(--status-urgent);
}

.notice-swiper {
  flex: 1;
  height: 34px;
}

.notice-row {
  height: 34px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  cursor: pointer;
}

.notice-text {
  flex: 1;
  font-size: 12px;
  color: var(--status-warning);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.notice-med {
  font-weight: 700;
  color: var(--text-main);
}

.notice-arrow {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  flex-shrink: 0;
}

.ai-entry-card {
  background: linear-gradient(135deg, #F0FAF7 0%, #FFFFFF 100%);
  border: 1px solid #C6E2DA;
  border-radius: 14px;
  padding: 12px 14px;
  margin-bottom: 10px;
}

.ai-entry-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}

.ai-entry-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.ai-badge-chip {
  font-size: 10px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 2px 6px;
  border-radius: 999px;
}

.ai-entry-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.ai-entry-arrow {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
}

.ai-entry-desc {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.45;
  margin-bottom: 10px;
}

.ai-pill-row {
  display: flex;
  gap: 8px;
}

.ai-pill {
  flex: 1;
  text-align: center;
  background-color: #FFFFFF;
  border: 1px solid #C6E2DA;
  border-radius: 10px;
  padding: 7px 6px;
}

.ai-pill-primary {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
}

.ai-pill-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary-dark);
}

.ai-pill-text-primary {
  font-size: 12px;
  font-weight: 600;
  color: #FFFFFF;
}

.quick-grid {
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 14px;
  padding: 12px 8px;
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 6px;
  margin-bottom: 10px;
}

.innovation-strip {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
  margin-bottom: 10px;
}

.innovation-chip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  border-radius: 12px;
  padding: 9px 10px;
  cursor: pointer;
}

.innovation-chip-er {
  background-color: #FEF2F2;
  border: 1px solid #FECACA;
}

.innovation-chip-report {
  background-color: #EDF7F5;
  border: 1px solid #B7DCD4;
}

.innovation-chip-badge {
  font-size: 10px;
  font-weight: 800;
  color: #FFFFFF;
  padding: 2px 6px;
  border-radius: 999px;
  flex-shrink: 0;
}

.innovation-chip-badge.is-er {
  background-color: #C62828;
}

.innovation-chip-badge.is-report {
  background-color: var(--color-primary);
}

.innovation-chip-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-main);
  flex: 1;
  text-align: right;
}

.care-er-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  background-color: #FEF2F2;
  border: 1.5px solid #FCA5A5;
  border-radius: 14px;
  padding: 12px 14px;
  margin-bottom: 12px;
  cursor: pointer;
}

.care-er-left {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  min-width: 0;
}

.care-er-badge {
  font-size: 11px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: #C62828;
  padding: 4px 8px;
  border-radius: 8px;
  flex-shrink: 0;
}

.care-er-text-col {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.care-er-title {
  font-size: 16px;
  font-weight: 800;
  color: #991B1B;
}

.care-er-sub {
  font-size: 12px;
  color: #B91C1C;
}

.care-er-arrow {
  font-size: 14px;
  font-weight: 800;
  color: #C62828;
  flex-shrink: 0;
}

.quick-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 5px;
  cursor: pointer;
}

.quick-icon-box {
  position: relative;
  width: 44px;
  height: 44px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.box-teal {
  background-color: #EDF7F5;
}

.box-amber {
  background-color: #FEF7E6;
}

.quick-icon {
  width: 24px;
  height: 24px;
}

.quick-badge {
  position: absolute;
  top: -4px;
  right: -4px;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background-color: var(--status-urgent);
  color: #FFFFFF;
  font-size: 10px;
  font-weight: 700;
  line-height: 16px;
  text-align: center;
}

.quick-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-main);
}

.stats-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
  margin-bottom: 10px;
}

.stat-pill {
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 10px;
  padding: 8px 4px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
  cursor: pointer;
}

.stat-pill.is-selected {
  box-shadow: 0 0 0 2px currentColor;
}

.pill-total {
  color: var(--color-primary);
}

.pill-total .stat-num {
  color: var(--color-primary-dark);
}

.pill-warning {
  color: var(--status-warning);
  background-color: #FFFDF7;
}

.pill-urgent {
  color: var(--status-urgent);
  background-color: #FFF9F9;
}

.pill-expired {
  color: var(--status-expired);
  background-color: #FDF2F2;
  border-color: #ECC0C0;
}

.stat-num {
  font-size: 18px;
  font-weight: 800;
  line-height: 1.2;
}

.stat-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary);
}

.expired-cleanup-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background-color: #FEF2F2;
  border: 1px solid #FECACA;
  border-radius: 10px;
  padding: 8px 12px;
  margin-bottom: 10px;
  cursor: pointer;
}

.expired-cleanup-text {
  font-size: 12px;
  font-weight: 700;
  color: #B91C1C;
}

.expired-cleanup-btn {
  font-size: 11px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: #C62828;
  padding: 3px 9px;
  border-radius: 999px;
  flex-shrink: 0;
}

.search-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 10px;
  padding: 4px 6px 4px 10px;
  margin-bottom: 10px;
}

.search-icon {
  width: 17px;
  height: 17px;
  flex-shrink: 0;
}

.search-input {
  flex: 1;
  height: 34px;
  font-size: 13px;
  color: var(--text-main);
}

.search-clear {
  font-size: 12px;
  color: var(--text-muted);
  padding: 0 4px;
}

.search-btn {
  margin: 0;
  height: 32px;
  line-height: 32px;
  padding: 0 12px;
  border-radius: 8px;
  background-color: var(--color-primary);
  color: #FFFFFF;
  font-size: 12px;
  font-weight: 600;
}

.filter-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}

.chip-scroll {
  width: 100%;
  white-space: nowrap;
}

.chip-row {
  display: inline-flex;
  gap: 8px;
}

.filter-chip {
  display: inline-block;
  padding: 5px 12px;
  border-radius: 999px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.filter-chip.is-active {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
  color: #FFFFFF;
}

.picker-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.picker-pill {
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 5px 10px;
}

.loc-scene-pill {
  background-color: #EDF7F5;
  border: 1px solid #B7DCD4;
  border-radius: 8px;
  padding: 5px 10px;
  cursor: pointer;
}

.loc-scene-text {
  font-size: 12px;
  color: var(--color-primary-dark);
  font-weight: 700;
}

.picker-text {
  font-size: 12px;
  color: var(--text-secondary);
  font-weight: 600;
}

.reset-link {
  font-size: 12px;
  color: var(--color-primary);
  font-weight: 600;
  margin-left: auto;
  padding: 4px 6px;
}

.loading-box {
  padding: 36px 0;
  text-align: center;
}

.loading-text {
  font-size: 13px;
  color: var(--text-muted);
}

.med-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.med-card {
  cursor: pointer;
  border-left-width: 4px;
}

.accent-safe {
  border-left-color: var(--status-safe);
}

.accent-warning {
  border-left-color: var(--status-warning);
}

.accent-urgent,
.accent-expired {
  border-left-color: var(--status-urgent);
}

.accent-empty {
  border-left-color: var(--border-line);
}

.med-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.med-title-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.cat-icon-box {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background-color: #F2F7F5;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.cat-icon {
  width: 19px;
  height: 19px;
}

.med-name {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.med-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 9px;
}

.meta-tag {
  font-size: 11px;
  color: var(--text-secondary);
  background-color: #EEF3F1;
  padding: 2px 8px;
  border-radius: 6px;
}

.low-stock-tag {
  font-size: 11px;
  font-weight: 700;
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
  padding: 2px 8px;
  border-radius: 6px;
}

.med-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.qty-info {
  display: flex;
  align-items: baseline;
}

.qty-label {
  font-size: 12px;
  color: var(--text-secondary);
}

.qty-value {
  font-size: 15px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.batch-count-text {
  font-size: 11px;
  color: var(--text-muted);
}

.nearest-text {
  font-size: 12px;
  color: var(--text-secondary);
}

.text-warning {
  color: var(--status-warning);
  font-weight: 600;
}

.text-urgent {
  color: var(--status-urgent);
  font-weight: 600;
}

.med-expired-tip {
  margin-top: 8px;
  padding-top: 7px;
  border-top: 1px solid #F3DCDC;
}

.med-expired-tip-text {
  font-size: 11px;
  font-weight: 600;
  color: var(--status-expired);
}

.today-plan-card {
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 14px;
  padding: 12px 14px;
  margin-bottom: 10px;
}

.plan-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.plan-head-left {
  display: flex;
  align-items: center;
  gap: 6px;
}

.plan-card-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.plan-progress-pill {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
}

.plan-manage-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  cursor: pointer;
}

.home-plan-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.home-plan-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  background-color: #F7FAF9;
  border: 1px solid #E2EBE7;
  border-radius: 10px;
  padding: 9px 10px;
  cursor: pointer;
}

.home-plan-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.home-plan-top {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.home-plan-slot {
  font-size: 11px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 1px 6px;
  border-radius: 999px;
}

.home-plan-name {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.home-plan-patient {
  font-size: 10px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 1px 6px;
  border-radius: 999px;
}

.home-plan-sub {
  font-size: 11px;
  color: var(--text-secondary);
}

.home-plan-btn {
  height: 30px;
  line-height: 30px;
  font-size: 12px;
  padding: 0 12px;
  flex-shrink: 0;
}

.home-plan-done {
  font-size: 12px;
  font-weight: 700;
  color: var(--status-safe);
  background-color: var(--status-safe-bg);
  padding: 4px 9px;
  border-radius: 999px;
  flex-shrink: 0;
}

.home-plan-empty {
  background-color: #F7FAF9;
  border: 1px dashed #C6DDD7;
  border-radius: 10px;
  padding: 10px;
  text-align: center;
  cursor: pointer;
}

.home-plan-empty-text {
  font-size: 12px;
  color: var(--color-primary-dark);
  font-weight: 600;
}

/* 长辈关怀大字模式首页样式 */
.care-home-body {
  padding: 0 14px;
}

.care-banner-card {
  margin-top: -24px;
  margin-bottom: 12px;
  background-color: #FFFFFF;
  border: 1.5px solid #B7DCD4;
  border-radius: 16px;
  padding: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  box-shadow: 0 6px 18px rgba(13, 122, 111, 0.08);
}

.care-banner-left {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.care-banner-title {
  font-size: 18px;
  font-weight: 800;
  color: var(--color-primary-dark);
}

.care-banner-sub {
  font-size: 13px;
  color: var(--text-secondary);
}

.care-exit-btn {
  background-color: #EEF6F4;
  color: var(--color-primary-dark);
  border: 1px solid #C2DED9;
  border-radius: 10px;
  height: 38px;
  line-height: 36px;
  font-size: 14px;
  font-weight: 700;
  padding: 0 12px;
  margin: 0;
  flex-shrink: 0;
}

.care-action-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
  margin-bottom: 12px;
}

.care-big-btn {
  background-color: #FFFFFF;
  border: 1.5px solid #C6DDD7;
  border-radius: 16px;
  padding: 14px 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
  text-align: center;
  cursor: pointer;
}

.care-big-primary {
  grid-column: 1 / -1;
  background: linear-gradient(135deg, #0D7A6F 0%, #149688 100%);
  border-color: #0D7A6F;
  padding: 18px 14px;
}

.care-big-icon {
  width: 34px;
  height: 34px;
  display: block;
}

.care-big-title-white {
  font-size: 20px;
  font-weight: 800;
  color: #FFFFFF;
}

.care-big-sub-white {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.92);
}

.care-big-title {
  font-size: 17px;
  font-weight: 800;
  color: var(--color-primary-dark);
}

.care-big-sub {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
}

.care-plan-card {
  margin-bottom: 12px;
  border: 1.5px solid #B7DCD4;
}

.care-plan-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.care-section-title {
  font-size: 17px;
  font-weight: 800;
  color: var(--color-primary-dark);
}

.care-more-link {
  font-size: 15px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.care-plan-item {
  background-color: #F7FAF9;
  border: 1px solid #DCE8E4;
  border-radius: 12px;
  padding: 12px;
  margin-bottom: 8px;
}

.care-plan-item:last-child {
  margin-bottom: 0;
}

.care-plan-top {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}

.care-time-pill {
  font-size: 14px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 2px 10px;
  border-radius: 999px;
}

.care-patient-pill {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 10px;
  border-radius: 999px;
}

.care-assist-tag {
  font-size: 12px;
  font-weight: 700;
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
  padding: 2px 9px;
  border-radius: 999px;
}

.care-plan-title {
  display: block;
  font-size: 18px;
  font-weight: 800;
  color: var(--text-main);
  margin-bottom: 3px;
}

.care-plan-meta {
  display: block;
  font-size: 14px;
  color: var(--text-secondary);
  margin-bottom: 10px;
}

.care-checkin-btn {
  width: 100%;
  height: 48px;
  line-height: 48px;
  font-size: 17px;
  font-weight: 700;
}

.care-done-pill {
  text-align: center;
  background-color: var(--status-safe-bg);
  color: var(--status-safe);
  border: 1px solid #B7DCD4;
  border-radius: 10px;
  height: 44px;
  line-height: 44px;
  font-size: 16px;
  font-weight: 700;
}

.care-search-bar {
  margin-bottom: 12px;
}

.care-med-card {
  padding: 16px 14px;
}

.care-med-name {
  font-size: 19px;
  font-weight: 800;
  color: var(--text-main);
  flex: 1;
  min-width: 0;
}

.care-med-meta {
  display: block;
  font-size: 15px;
  color: var(--text-secondary);
  margin: 6px 0 8px;
}

.care-med-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.care-med-qty {
  font-size: 17px;
  font-weight: 800;
  color: var(--color-primary-dark);
}

.care-med-exp {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-secondary);
}

.med-thumb-box {
  position: relative;
  width: 56px;
  height: 56px;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid #C8DDD7;
  background-color: #F2F7F5;
  flex-shrink: 0;
}

.med-thumb-img {
  width: 100%;
  height: 100%;
  display: block;
}

.thumb-pin-badge {
  position: absolute;
  right: 2px;
  top: 2px;
  font-size: 9px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: rgba(198, 40, 40, 0.9);
  padding: 1px 4px;
  border-radius: 999px;
  line-height: 1.2;
}

.med-pin-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-bottom: 8px;
}

.med-pin-chip {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid transparent;
}

.pin-tone-red {
  background-color: #FDECEC;
  border-color: #F5B8B8;
  color: #B71C1C;
}

.pin-tone-amber {
  background-color: #FEF3C7;
  border-color: #F6D57A;
  color: #B45309;
}

.pin-tone-teal {
  background-color: #E6F5F3;
  border-color: #A9D9D1;
  color: #0A4D46;
}

.pin-tone-blue {
  background-color: #EBF2FE;
  border-color: #B8D0FA;
  color: #1E40AF;
}

.care-med-top-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 4px;
}

.care-med-thumb-wrap {
  position: relative;
  width: 72px;
  height: 72px;
  border-radius: 12px;
  overflow: hidden;
  border: 1.5px solid #B7DCD4;
  background-color: #F2F7F5;
  flex-shrink: 0;
}

.care-med-thumb {
  width: 100%;
  height: 100%;
  display: block;
}

.care-med-title-col {
  flex: 1;
  min-width: 0;
}

.checkin-modal-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1150;
  background-color: rgba(17, 24, 22, 0.58);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.checkin-modal-card {
  width: 100%;
  max-width: 420px;
  max-height: 88vh;
  overflow-y: auto;
  background-color: #FFFFFF;
  border-radius: 14px;
  padding: 16px;
  box-shadow: 0 12px 32px rgba(17, 24, 22, 0.2);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.checkin-modal-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.checkin-modal-meta {
  font-size: 13px;
  color: var(--color-primary-dark);
  font-weight: 600;
}

.checkin-modal-actions {
  display: flex;
  gap: 10px;
  margin-top: 4px;
}

.checkin-modal-btn {
  flex: 1;
}
</style>
