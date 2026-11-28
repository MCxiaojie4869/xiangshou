<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { getCabinetAnalyticsApi } from "@/api/medicine";
import type { CabinetAnalyticsOut, ExpiryTimelineBucket } from "@/api/types";
import BatchCleanupModal from "@/components/BatchCleanupModal.vue";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useUserStore } from "@/stores/user";
import { formatQty } from "@/utils/format";
import { goHomeFallback, shouldShowHomeFallback } from "@/utils/nav";

const userStore = useUserStore();

const ready = ref(false);
const showHomeFallback = ref(false);
const loading = ref(false);
const data = ref<CabinetAnalyticsOut | null>(null);
const timelineFilter = ref<"all" | "urgent_expired" | "upcoming_31_90">("all");
const showCleanupModal = ref(false);

const healthTagText = computed(() => {
  const score = data.value?.health_score ?? 100;
  if (score >= 85) return "药箱状态优秀";
  if (score >= 65) return "整体可控 · 注意临期";
  return "存在过期/临期风险 · 建议处理";
});

const photoRatioText = computed(() => {
  if (!data.value || data.value.total_medicines <= 0) return "0/0";
  return `${data.value.photo_covered_count}/${data.value.total_medicines}`;
});

function segWidthPct(count: number): string {
  const total = data.value?.active_batches ?? 0;
  if (total <= 0 || count <= 0) return "0%";
  return `${Math.max(4, Math.round((count / total) * 100))}%`;
}

const filteredBuckets = computed<ExpiryTimelineBucket[]>(() => {
  const buckets = data.value?.timeline_buckets ?? [];
  if (timelineFilter.value === "urgent_expired") {
    return buckets.filter((b) => b.key === "expired" || b.key === "within_30d");
  }
  if (timelineFilter.value === "upcoming_31_90") {
    return buckets.filter((b) => b.key === "days_31_60" || b.key === "days_61_90");
  }
  return buckets;
});

const visibleBuckets = computed<ExpiryTimelineBucket[]>(() =>
  filteredBuckets.value.filter((bucket) => bucket.count > 0),
);

const hasTimelineItems = computed(() => visibleBuckets.value.length > 0);

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  showHomeFallback.value = shouldShowHomeFallback();
  ready.value = true;
  await loadAnalytics();
});

async function loadAnalytics(): Promise<void> {
  loading.value = true;
  try {
    data.value = await getCabinetAnalyticsApi();
  } catch {
    // error toast handled by request wrapper
  } finally {
    loading.value = false;
  }
}

function formatItemDays(days: number): string {
  if (days <= 0) return `已过期 ${Math.abs(days)} 天`;
  return `剩 ${days} 天`;
}

function goDetail(medId: number): void {
  uni.navigateTo({ url: `/pages/medicine-detail/index?id=${medId}` });
}

function goPlans(): void {
  uni.navigateTo({ url: "/pages/plans/index" });
}
</script>

<template>
  <view v-if="ready" class="page-shell analytics-page">
    <view class="nav-top-row">
      <text
        v-if="showHomeFallback"
        class="nav-back-text"
        @click="goHomeFallback()"
      >
        ⌂ 回首页
      </text>
      <text v-else class="nav-sub-caption">实时效期轴与 7 日依从统计</text>
      <text class="nav-refresh-text" @click="loadAnalytics">
        {{ loading ? "刷新中..." : "↻ 刷新报表" }}
      </text>
    </view>

    <view v-if="loading && !data" class="card loading-card">
      <text class="loading-text">正在汇总药箱效期时间轴与用药依从率...</text>
    </view>

    <template v-else-if="data">
      <!-- 药箱健康度综合概览 -->
      <view class="card hero-score-card xs-fade-up">
        <view class="hero-top">
          <view>
            <text class="hero-eyebrow">家庭药箱实时体检</text>
            <view class="hero-score-row">
              <text class="hero-score-num">{{ data.health_score }}</text>
              <text class="hero-score-unit">分</text>
            </view>
          </view>
          <text class="hero-status-pill">{{ healthTagText }}</text>
        </view>

        <view class="dist-bar-track">
          <view
            class="dist-seg seg-safe"
            :style="{ width: segWidthPct(data.safe_count) }"
          />
          <view
            class="dist-seg seg-warning"
            :style="{ width: segWidthPct(data.warning_count) }"
          />
          <view
            class="dist-seg seg-urgent"
            :style="{ width: segWidthPct(data.urgent_count) }"
          />
          <view
            class="dist-seg seg-expired"
            :style="{ width: segWidthPct(data.expired_count) }"
          />
        </view>

        <view class="legend-grid">
          <view class="legend-item">
            <view class="legend-dot seg-safe" />
            <text class="legend-text">安全 {{ data.safe_count }}</text>
          </view>
          <view class="legend-item">
            <view class="legend-dot seg-warning" />
            <text class="legend-text">临期 {{ data.warning_count }}</text>
          </view>
          <view class="legend-item">
            <view class="legend-dot seg-urgent" />
            <text class="legend-text">紧急 {{ data.urgent_count }}</text>
          </view>
          <view class="legend-item">
            <view class="legend-dot seg-expired" />
            <text class="legend-text">过期 {{ data.expired_count }}</text>
          </view>
        </view>

        <view class="kpi-strip">
          <view class="kpi-box">
            <text class="kpi-num">{{ data.total_medicines }}</text>
            <text class="kpi-label">在库药种</text>
          </view>
          <view class="kpi-box">
            <text class="kpi-num">{{ data.opened_batch_count }}</text>
            <text class="kpi-label">开封效期追踪</text>
          </view>
          <view class="kpi-box">
            <text class="kpi-num">{{ photoRatioText }}</text>
            <text class="kpi-label">实物图建档</text>
          </view>
        </view>
      </view>

      <!-- 未来 90 天临期预警时间轴 -->
      <view class="card sec-card xs-fade-up" style="animation-delay: 40ms">
        <view class="sec-head">
          <text class="sec-title">未来 90 天效期时间轴</text>
          <text class="sec-sub">点击批次可直达处理</text>
        </view>

        <view class="filter-row">
          <text
            class="filter-pill"
            :class="{ 'is-active': timelineFilter === 'all' }"
            @click="timelineFilter = 'all'"
          >
            全部 90 天内
          </text>
          <text
            class="filter-pill"
            :class="{ 'is-active': timelineFilter === 'urgent_expired' }"
            @click="timelineFilter = 'urgent_expired'"
          >
            已过期 & 30 天内
          </text>
          <text
            class="filter-pill"
            :class="{ 'is-active': timelineFilter === 'upcoming_31_90' }"
            @click="timelineFilter = 'upcoming_31_90'"
          >
            31–90 天关注
          </text>
        </view>

        <view v-if="hasTimelineItems" class="timeline-list">
          <view
            v-for="bucket in visibleBuckets"
            :key="bucket.key"
            class="timeline-bucket"
          >
            <view class="bucket-head">
              <view class="bucket-dot" :class="`tone-${bucket.tone}`" />
              <text class="bucket-title">{{ bucket.title }}</text>
              <text
                v-if="bucket.key === 'expired' && bucket.count > 0"
                class="bucket-clean-btn xs-pressable"
                @click="showCleanupModal = true"
              >
                一键批量清理 ›
              </text>
              <text class="bucket-count" :class="`tone-${bucket.tone}`">
                {{ bucket.count }} 批
              </text>
            </view>

            <view class="bucket-items">
              <view
                v-for="item in bucket.items"
                :key="item.batch_id"
                class="timeline-item xs-pressable"
                @click="goDetail(item.med_id)"
              >
                <view class="tl-item-main">
                  <view class="tl-item-top">
                    <text class="tl-med-name">{{ item.medicine_name }}</text>
                    <text v-if="item.is_opened" class="tl-opened-tag">已开封折算</text>
                  </view>
                  <text class="tl-item-sub">
                    {{ item.location }} · 余 {{ formatQty(item.qty) }} {{ item.unit }} · 有效至 {{ item.effective_expire_date }}
                  </text>
                </view>
                <text class="tl-days-pill" :class="`tone-${bucket.tone}`">
                  {{ formatItemDays(item.remaining_days) }}
                </text>
              </view>
            </view>
          </view>
        </view>
        <text v-else class="empty-tip">
          当前筛选窗口内暂无过期或临期批次，药箱效期状态很安全 ✓
        </text>
      </view>

      <!-- 近 7 天用药计划依从率 -->
      <view class="card sec-card xs-fade-up" style="animation-delay: 80ms">
        <view class="sec-head">
          <view class="adh-head-left">
            <text class="sec-title">近 7 天用药打卡依从率</text>
            <text class="adh-rate-pill">{{ data.adherence_7d_rate }}%</text>
          </view>
          <text class="sec-link" @click="goPlans">管理计划 ›</text>
        </view>

        <text class="adh-summary">
          近 7 天累计打卡 {{ data.adherence_7d_completed }} / {{ data.adherence_7d_scheduled }} 次常规用药计划
        </text>

        <view class="bar-chart">
          <view
            v-for="day in data.adherence_7d"
            :key="day.date_str"
            class="bar-col"
          >
            <text class="bar-top-label">
              {{ day.scheduled > 0 ? `${day.completed}/${day.scheduled}` : "-" }}
            </text>
            <view class="bar-track">
              <view
                class="bar-fill"
                :style="{ height: `${day.scheduled > 0 ? Math.max(8, day.rate_pct) : 4}%` }"
                :class="{ 'is-zero': day.completed === 0 }"
              />
            </view>
            <text class="bar-day-label">{{ day.label }}</text>
          </view>
        </view>
      </view>

      <!-- 分类与存放位置分布 -->
      <view class="card sec-card xs-fade-up" style="animation-delay: 120ms">
        <text class="sec-title" style="margin-bottom: 10px">药品分类与位置分布</text>

        <text class="sub-block-title">按症状分类（共 {{ data.category_stats.length }} 类）</text>
        <view v-if="data.category_stats.length > 0" class="hbar-list">
          <view
            v-for="cat in data.category_stats"
            :key="cat.category"
            class="hbar-row"
          >
            <view class="hbar-label-row">
              <text class="hbar-name">{{ cat.category }}</text>
              <text class="hbar-val">
                {{ cat.medicine_count }} 种（{{ cat.share_pct }}%）
              </text>
            </view>
            <view class="hbar-track">
              <view
                class="hbar-fill"
                :style="{ width: `${Math.max(6, cat.share_pct)}%` }"
              />
            </view>
          </view>
        </view>
        <text v-else class="empty-tip">暂无药品分类数据</text>

        <text class="sub-block-title" style="margin-top: 12px">
          按存放位置（共 {{ data.location_stats.length }} 处）
        </text>
        <view v-if="data.location_stats.length > 0" class="hbar-list">
          <view
            v-for="loc in data.location_stats"
            :key="loc.location"
            class="hbar-row"
          >
            <view class="hbar-label-row">
              <text class="hbar-name">{{ loc.location }}</text>
              <text class="hbar-val">
                {{ loc.medicine_count }} 种（{{ loc.share_pct }}%）
              </text>
            </view>
            <view class="hbar-track">
              <view
                class="hbar-fill hbar-fill-loc"
                :style="{ width: `${Math.max(6, loc.share_pct)}%` }"
              />
            </view>
          </view>
        </view>
      </view>
    </template>

    <MedicalDisclaimer variant="compact" />

    <BatchCleanupModal
      :visible="showCleanupModal"
      @close="showCleanupModal = false"
      @cleaned="loadAnalytics"
    />
  </view>
</template>

<style scoped>
.analytics-page {
  padding-bottom: 36px;
}

.nav-top-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.nav-back-text,
.nav-refresh-text {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
  cursor: pointer;
}

.nav-sub-caption {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.loading-card {
  text-align: center;
  padding: 24px 12px;
}

.loading-text {
  font-size: 13px;
  color: var(--text-secondary);
}

.hero-score-card {
  margin-bottom: 10px;
  background: linear-gradient(145deg, #0D7A6F 0%, #095850 100%);
  color: #FFFFFF;
}

.hero-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.hero-eyebrow {
  display: block;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.84);
}

.hero-score-row {
  display: flex;
  align-items: baseline;
  gap: 4px;
}

.hero-score-num {
  font-size: 34px;
  font-weight: 800;
  color: #FFFFFF;
  line-height: 1.1;
}

.hero-score-unit {
  font-size: 14px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.9);
}

.hero-status-pill {
  font-size: 11px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: rgba(255, 255, 255, 0.18);
  padding: 4px 10px;
  border-radius: 999px;
}

.dist-bar-track {
  display: flex;
  height: 10px;
  border-radius: 999px;
  overflow: hidden;
  background-color: rgba(255, 255, 255, 0.2);
  margin-bottom: 8px;
}

.dist-seg {
  height: 100%;
}

.seg-safe {
  background-color: #34D399;
}

.seg-warning {
  background-color: #FBBF24;
}

.seg-urgent {
  background-color: #FB7185;
}

.seg-expired {
  background-color: #DC2626;
}

.legend-grid {
  display: flex;
  justify-content: space-between;
  gap: 6px;
  margin-bottom: 12px;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 4px;
}

.legend-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.legend-text {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.92);
  font-weight: 600;
}

.kpi-strip {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.kpi-box {
  background-color: rgba(255, 255, 255, 0.14);
  border-radius: 10px;
  padding: 8px 6px;
  text-align: center;
}

.kpi-num {
  display: block;
  font-size: 16px;
  font-weight: 800;
  color: #FFFFFF;
}

.kpi-label {
  display: block;
  font-size: 10px;
  color: rgba(255, 255, 255, 0.84);
  margin-top: 2px;
}

.sec-card {
  margin-bottom: 10px;
}

.sec-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.sec-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.sec-sub {
  font-size: 11px;
  color: var(--text-muted);
}

.sec-link {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  cursor: pointer;
}

.filter-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.filter-pill {
  font-size: 11px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 999px;
  background-color: #F4F7F6;
  color: var(--text-secondary);
  cursor: pointer;
}

.filter-pill.is-active {
  background-color: var(--color-primary);
  color: #FFFFFF;
}

.timeline-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.bucket-head {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
}

.bucket-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
}

.bucket-dot.tone-expired {
  background-color: #B91C1C;
}

.bucket-dot.tone-urgent {
  background-color: #E11D48;
}

.bucket-dot.tone-warning {
  background-color: #D97706;
}

.bucket-dot.tone-safe {
  background-color: #0D7A6F;
}

.bucket-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
  flex: 1;
}

.bucket-clean-btn {
  font-size: 11px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: #C62828;
  padding: 2px 9px;
  border-radius: 999px;
  flex-shrink: 0;
  cursor: pointer;
}

.bucket-count,
.tl-days-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  flex-shrink: 0;
}

.tone-expired.bucket-count,
.tone-expired.tl-days-pill {
  background-color: #FDECEC;
  color: #B91C1C;
}

.tone-urgent.bucket-count,
.tone-urgent.tl-days-pill {
  background-color: #FFE4E6;
  color: #BE123C;
}

.tone-warning.bucket-count,
.tone-warning.tl-days-pill {
  background-color: #FEF3C7;
  color: #B45309;
}

.tone-safe.bucket-count,
.tone-safe.tl-days-pill {
  background-color: #E6F5F3;
  color: #0D7A6F;
}

.bucket-items {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-left: 14px;
  border-left: 2px solid #E5EFEA;
}

.timeline-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background-color: #F8FBFA;
  border: 1px solid #E5EFEA;
  border-radius: 10px;
  padding: 8px 10px;
  cursor: pointer;
}

.tl-item-main {
  flex: 1;
  min-width: 0;
}

.tl-item-top {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.tl-med-name {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.tl-opened-tag {
  font-size: 10px;
  font-weight: 700;
  color: #B45309;
  background-color: #FEF3C7;
  padding: 1px 6px;
  border-radius: 999px;
}

.tl-item-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.adh-head-left {
  display: flex;
  align-items: center;
  gap: 6px;
}

.adh-rate-pill {
  font-size: 11px;
  font-weight: 800;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
}

.adh-summary {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 10px;
}

.bar-chart {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 6px;
  align-items: end;
}

.bar-col {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.bar-top-label {
  font-size: 10px;
  font-weight: 700;
  color: var(--text-secondary);
}

.bar-track {
  width: 100%;
  max-width: 24px;
  height: 76px;
  border-radius: 8px;
  background-color: #EDF3F1;
  display: flex;
  align-items: flex-end;
  overflow: hidden;
}

.bar-fill {
  width: 100%;
  background: linear-gradient(180deg, #0D7A6F 0%, #34D399 100%);
  border-radius: 8px;
}

.bar-fill.is-zero {
  background: #CBD9D4;
}

.bar-day-label {
  font-size: 10px;
  color: var(--text-muted);
  font-weight: 600;
}

.sub-block-title {
  display: block;
  font-size: 12px;
  font-weight: 700;
  color: var(--text-secondary);
  margin-bottom: 8px;
}

.hbar-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.hbar-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.hbar-label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
}

.hbar-name {
  font-weight: 600;
  color: var(--text-main);
}

.hbar-val {
  font-size: 11px;
  color: var(--text-secondary);
}

.hbar-track {
  height: 8px;
  border-radius: 999px;
  background-color: #EDF3F1;
  overflow: hidden;
}

.hbar-fill {
  height: 100%;
  border-radius: 999px;
  background-color: var(--color-primary);
}

.hbar-fill-loc {
  background-color: #D97706;
}

.empty-tip {
  font-size: 12px;
  color: var(--text-muted);
}
</style>
