<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { lookupBarcodeApi } from "@/api/catalog";
import { listMedicinesApi } from "@/api/medicine";
import type { MedicineListItem } from "@/api/types";
import BottomNav from "@/components/BottomNav.vue";
import EmptyState from "@/components/EmptyState.vue";
import SafetyGuideModal from "@/components/SafetyGuideModal.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useRecognizeStore } from "@/stores/recognize";
import { useUserStore } from "@/stores/user";
import { TARGET_GROUPS, formatQty, formatRemainingText } from "@/utils/format";
import { getCategoryIcon } from "@/utils/safetyGuides";

const userStore = useUserStore();
const medicineStore = useMedicineStore();
const recognizeStore = useRecognizeStore();

const ready = ref(false);
const currentSlide = ref(0);
const noticeSourceMedicines = ref<MedicineListItem[]>([]);
let searchTimer: ReturnType<typeof setTimeout> | null = null;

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

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  ready.value = true;
  try {
    await medicineStore.refreshHome();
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
  const dash = medicineStore.dashboard;
  if (dash && dash.expired_count > 0) {
    medicineStore.statusFilter = "EXPIRED";
  } else if (dash && dash.urgent_count > 0) {
    medicineStore.statusFilter = "URGENT";
  } else {
    medicineStore.resetFilters();
  }
  medicineStore.fetchMedicines();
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
</script>

<template>
  <view v-if="ready" class="home-page">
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
        <view class="header-manual-pill xs-pressable" @click="goAddMedicine">
          <text class="manual-pill-text">+ 建档</text>
        </view>
      </view>
    </view>

    <view class="home-body">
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
                <text class="banner-cta cta-on-dark">立即巡检 →</text>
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
          <swiper-item @click="goFamily">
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
        <scroll-view class="chip-scroll" scroll-x>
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

          <text
            v-if="medicineStore.hasActiveFilters"
            class="reset-link"
            @click="handleResetFilters"
          >
            重置筛选
          </text>
        </view>
      </view>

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
              <view class="cat-icon-box">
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
    </view>

    <SafetyGuideModal />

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
}

.greeting-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.greeting-text {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.9);
}

.role-pill {
  font-size: 10px;
  font-weight: 600;
  color: #FFFFFF;
  background-color: rgba(255, 255, 255, 0.2);
  padding: 1px 7px;
  border-radius: 999px;
}

.header-manual-pill {
  background-color: rgba(255, 255, 255, 0.18);
  border: 1px solid rgba(255, 255, 255, 0.35);
  border-radius: 999px;
  padding: 6px 12px;
  cursor: pointer;
  flex-shrink: 0;
  white-space: nowrap;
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
</style>
