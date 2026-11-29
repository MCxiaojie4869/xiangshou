<script setup lang="ts">
import { computed, ref } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";
import { getEmergencyCardApi, listHealthProfilesApi } from "@/api/healthProfile";
import type { EmergencyCardOut, HealthProfileOut } from "@/api/types";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import MedicineAvatar from "@/components/MedicineAvatar.vue";
import PatientPickerModal from "@/components/PatientPickerModal.vue";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import { formatDateTime, formatQty } from "@/utils/format";
import { goHomeFallback, shouldShowHomeFallback } from "@/utils/nav";

const userStore = useUserStore();
const uiStore = useUiStore();

const ready = ref(false);
const showHomeFallback = ref(false);
const loading = ref(false);
const profiles = ref<HealthProfileOut[]>([]);
const selectedProfileId = ref<number | null>(null);
const routeProfileId = ref<number | null>(null);
const card = ref<EmergencyCardOut | null>(null);
const erShowMode = ref(false);
const showMemberPicker = ref(false);
const showCopyPreview = ref(false);

const hasAllergies = computed(() => (card.value?.profile.allergies.length ?? 0) > 0);
const hasChronicOrSpecial = computed(() => {
  if (!card.value) return false;
  const p = card.value.profile;
  return (
    p.chronic_conditions.length > 0 ||
    (Boolean(p.special_status) && p.special_status !== "无特殊") ||
    Boolean(p.notes)
  );
});

const patientInitial = computed(() => {
  const name = (card.value?.profile.name || "").trim();
  return name ? name.slice(0, 1) : "患";
});

onLoad((query) => {
  const rawId = Number(query?.profileId);
  if (Number.isFinite(rawId) && rawId > 0) {
    routeProfileId.value = rawId;
  }
});

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  showHomeFallback.value = shouldShowHomeFallback();
  if (uiStore.careMode) {
    erShowMode.value = true;
  }
  ready.value = true;
  await loadProfilesAndCard();
});

async function loadProfilesAndCard(): Promise<void> {
  loading.value = true;
  try {
    const list = await listHealthProfilesApi();
    profiles.value = list;
    if (list.length === 0) {
      card.value = null;
      return;
    }

    let targetId = routeProfileId.value ?? selectedProfileId.value;
    if (!targetId || !list.some((p) => p.id === targetId)) {
      const preferred = list.find((p) => p.allergies.length > 0) || list[0];
      targetId = preferred.id;
    }
    routeProfileId.value = null;
    selectedProfileId.value = targetId;
    card.value = await getEmergencyCardApi(targetId);
  } catch {
    // error toast handled by request wrapper
  } finally {
    loading.value = false;
  }
}

async function selectMember(profile: HealthProfileOut): Promise<void> {
  if (selectedProfileId.value === profile.id && card.value) return;
  selectedProfileId.value = profile.id;
  loading.value = true;
  try {
    card.value = await getEmergencyCardApi(profile.id);
  } catch {
    // handled in request wrapper
  } finally {
    loading.value = false;
  }
}

async function handleSelectMemberById(profileId: number | null): Promise<void> {
  if (!profileId) return;
  const target = profiles.value.find((p) => p.id === profileId);
  if (target) {
    await selectMember(target);
  }
}

function handleCopySummary(): void {
  if (!card.value) return;
  uni.setClipboardData({
    data: card.value.copy_text,
    success: () => {
      uni.showToast({ title: "已复制急救摘要，可直接粘贴给医生", icon: "success" });
    },
  });
}

function goEditProfiles(): void {
  uni.navigateTo({ url: "/pages/health-profiles/index" });
}

function goMedDetail(medId: number | null): void {
  if (!medId) return;
  uni.navigateTo({ url: `/pages/medicine-detail/index?id=${medId}` });
}
</script>

<template>
  <view
    v-if="ready"
    class="page-shell er-page"
    :class="{ 'is-er-large': erShowMode || uiStore.careMode }"
  >
    <!-- 急诊纯净大字出示模式顶部红条 -->
    <view
      v-if="erShowMode"
      class="er-active-banner xs-fade-up"
      data-testid="er-active-banner"
    >
      <view class="er-banner-left">
        <text class="er-banner-badge">急诊出示</text>
        <text class="er-banner-title">急诊就医信息卡（大字纯净展示中）</text>
      </view>
      <text class="er-banner-exit xs-pressable" @click="erShowMode = false">
        退出出示
      </text>
    </view>

    <!-- 标准顶部操作条（不重复渲染返航按钮，仅无历史栈时按需兜底回首页） -->
    <view v-else class="nav-top-row">
      <text
        v-if="showHomeFallback"
        class="nav-back-text"
        @click="goHomeFallback()"
      >
        ⌂ 回首页
      </text>
      <text v-else class="nav-sub-caption">就诊时直接出示或复制给医生</text>
      <view
        class="er-mode-pill xs-pressable"
        data-testid="er-mode-toggle"
        @click="erShowMode = true"
      >
        <text class="er-mode-text">🏥 急诊大字出示</text>
      </view>
    </view>

    <view v-if="loading && !card" class="card loading-card">
      <text class="loading-text">正在汇总患者健康档案与近 7 天用药记录...</text>
    </view>

    <template v-else-if="card">
      <!-- 深青医疗证件头卡 -->
      <view class="er-hero-card xs-fade-up">
        <view class="hero-top-row">
          <view class="hero-identity">
            <view class="hero-avatar">
              <text class="hero-avatar-text">{{ patientInitial }}</text>
            </view>
            <view class="hero-title-col">
              <view class="hero-name-row">
                <text class="hero-name">{{ card.profile.name }}</text>
                <text class="hero-pill">{{ card.profile.relation }}</text>
                <text class="hero-pill">{{ card.profile.age_group }}</text>
              </view>
              <text class="hero-meta">
                <text v-if="card.profile.gender">{{ card.profile.gender }} · </text>
                <text v-if="card.age_years !== null">{{ card.age_years }} 岁 · </text>
                {{ card.family_name }}
              </text>
            </view>
          </view>

          <view
            v-if="!erShowMode && profiles.length > 0"
            class="hero-switch-btn xs-pressable"
            data-testid="er-switch-member-btn"
            @click="showMemberPicker = true"
          >
            <text class="hero-switch-text">切换成员 ›</text>
          </view>
          <text v-else class="er-id-badge">就医速览卡</text>
        </view>

        <text class="hero-time">
          汇总时间：{{ formatDateTime(card.generated_at) }}
        </text>

        <!-- 三格核心速览数 -->
        <view class="hero-stats-strip">
          <view class="hero-stat-cell" :class="{ 'is-alert': hasAllergies }">
            <text class="hero-stat-num">{{ card.profile.allergies.length }}</text>
            <text class="hero-stat-label">药物过敏项</text>
          </view>
          <view class="hero-stat-cell">
            <text class="hero-stat-num">{{ card.active_plans.length }}</text>
            <text class="hero-stat-label">常规在服药</text>
          </view>
          <view class="hero-stat-cell">
            <text class="hero-stat-num">{{ card.recent_intakes_7d.length }}</text>
            <text class="hero-stat-label">近7天服药</text>
          </view>
        </view>
      </view>

      <!-- 最高优先级：药物过敏史红框置顶 -->
      <view
        class="allergy-banner xs-fade-up"
        :class="hasAllergies ? 'is-danger' : 'is-safe'"
        style="animation-delay: 40ms"
      >
        <view class="allergy-head">
          <text class="allergy-title">
            {{ hasAllergies ? "⚠ 重点警示：药物过敏史" : "✓ 已知药物过敏史" }}
          </text>
          <text v-if="hasAllergies" class="allergy-count">
            共 {{ card.profile.allergies.length }} 项
          </text>
        </view>
        <view v-if="hasAllergies" class="allergy-pills">
          <text
            v-for="item in card.profile.allergies"
            :key="item"
            class="allergy-item-pill"
          >
            禁止 / 慎用：{{ item }}
          </text>
        </view>
        <text v-else class="allergy-safe-text">
          当前档案未登记已知药物过敏史，就诊时仍请当面与医生确认。
        </text>
      </view>

      <!-- 慢病与特殊状况 -->
      <view class="card er-section xs-fade-up" style="animation-delay: 70ms">
        <text class="sec-title">慢病背景与特殊用药提醒</text>
        <template v-if="hasChronicOrSpecial">
          <view v-if="card.profile.chronic_conditions.length > 0" class="chip-row">
            <text
              v-for="cond in card.profile.chronic_conditions"
              :key="cond"
              class="chronic-pill"
            >
              {{ cond }}
            </text>
          </view>
          <text
            v-if="card.profile.special_status && card.profile.special_status !== '无特殊'"
            class="special-banner"
          >
            ⚠ 特别注意：{{ card.profile.special_status }}
          </text>
          <text v-if="card.profile.notes" class="profile-note">
            档案备注：{{ card.profile.notes }}
          </text>
        </template>
        <text v-else class="empty-note">暂无已登记的慢病或特殊生理状况</text>
      </view>

      <!-- 常规在服药计划（接入统一药盒封面） -->
      <view class="card er-section xs-fade-up" style="animation-delay: 100ms">
        <view class="sec-head">
          <text class="sec-title" style="margin-bottom: 0">常规在服药清单</text>
          <text class="sec-count">{{ card.active_plans.length }} 项</text>
        </view>
        <view v-if="card.active_plans.length > 0" class="er-list">
          <view
            v-for="plan in card.active_plans"
            :key="plan.plan_id"
            class="er-list-row xs-pressable"
            @click="goMedDetail(plan.med_id)"
          >
            <MedicineAvatar
              :image-url="plan.image_url"
              :category="plan.category"
              size="xs"
            />
            <view class="er-row-main">
              <view class="er-row-top">
                <text class="er-slot-tag">{{ plan.time_slot }}</text>
                <text class="er-med-name">{{ plan.medicine_name }}</text>
              </view>
              <text class="er-row-sub">
                每次 {{ formatQty(plan.dose_amount) }} {{ plan.dose_unit }} · {{ plan.frequency }}
                <text v-if="plan.note"> · {{ plan.note }}</text>
              </text>
            </view>
            <text
              class="er-status-tag"
              :class="plan.checked_in_today ? 'is-done' : 'is-pending'"
            >
              {{ plan.checked_in_today ? "今日已服" : "常规在服" }}
            </text>
          </view>
        </view>
        <text v-else class="empty-note">暂无关联该成员的每日用药计划</text>
      </view>

      <!-- 近 7 天实际服药流水（接入统一药盒封面） -->
      <view class="card er-section xs-fade-up" style="animation-delay: 130ms">
        <view class="sec-head">
          <text class="sec-title" style="margin-bottom: 0">近 7 天实际服药记录</text>
          <text class="sec-count">{{ card.recent_intakes_7d.length }} 条</text>
        </view>
        <view v-if="card.recent_intakes_7d.length > 0" class="er-list">
          <view
            v-for="intake in card.recent_intakes_7d"
            :key="intake.log_id"
            class="er-list-row xs-pressable"
            @click="goMedDetail(intake.med_id)"
          >
            <MedicineAvatar
              :image-url="intake.image_url"
              :category="intake.category"
              size="xs"
            />
            <view class="er-row-main">
              <view class="er-row-top">
                <text class="er-med-name">{{ intake.medicine_name }}</text>
                <text class="er-dose-tag">
                  取用 {{ formatQty(intake.amount) }} {{ intake.unit }}
                </text>
              </view>
              <text class="er-row-sub">
                {{ formatDateTime(intake.taken_at) }}
                <text v-if="intake.note"> · {{ intake.note }}</text>
              </text>
            </view>
          </view>
        </view>
        <text v-else class="empty-note">近 7 天内暂无该成员的出库服药记录</text>
      </view>
    </template>

    <MedicalDisclaimer variant="compact" />

    <!-- 吸底固定行动栏 -->
    <view v-if="card" class="er-sticky-bar">
      <view v-if="!erShowMode" class="er-sec-ops">
        <button
          class="btn-outline er-mini-btn xs-pressable"
          data-testid="er-preview-text-btn"
          @click="showCopyPreview = true"
        >
          预览文本
        </button>
        <button
          class="btn-outline er-mini-btn xs-pressable"
          @click="goEditProfiles"
        >
          完善档案
        </button>
      </view>
      <button
        class="btn-primary er-copy-btn xs-pressable"
        data-testid="er-copy-btn"
        @click="handleCopySummary"
      >
        一键复制摘要发给医生
      </button>
    </view>

    <!-- 切换成员底部弹窗（仅成员单选，不显示全家通用） -->
    <PatientPickerModal
      v-model:visible="showMemberPicker"
      :model-value="selectedProfileId"
      :profiles="profiles"
      :allow-family-all="false"
      title="切换就医速览成员"
      subtitle="选择要出示给医生查看的家庭成员健康档案"
      @update:model-value="handleSelectMemberById"
    />

    <!-- 急救文本摘要预览弹窗 -->
    <view
      v-if="showCopyPreview && card"
      class="modal-mask xs-mask-in"
      @click="showCopyPreview = false"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <view class="modal-head">
          <text class="modal-title">发给医生的纯文本摘要预览</text>
          <text class="modal-close" @click="showCopyPreview = false">关闭</text>
        </view>
        <scroll-view scroll-y class="preview-scroll">
          <text class="preview-code-text" selectable>{{ card.copy_text }}</text>
        </scroll-view>
        <view class="modal-actions">
          <button
            class="btn-outline modal-act-btn"
            @click="showCopyPreview = false"
          >
            关闭
          </button>
          <button
            class="btn-primary modal-act-btn xs-pressable"
            @click="handleCopySummary"
          >
            复制全文
          </button>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.er-page {
  padding-bottom: 96px;
}

.nav-top-row {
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

.nav-sub-caption {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.er-mode-pill {
  padding: 5px 12px;
  border-radius: 999px;
  background-color: #FFFFFF;
  border: 1px solid #C8DDD7;
  cursor: pointer;
}

.er-mode-text {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.er-active-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background-color: #B91C1C;
  border-radius: 12px;
  padding: 10px 12px;
  margin-bottom: 10px;
  box-shadow: 0 4px 12px rgba(185, 28, 28, 0.22);
}

.er-banner-left {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: 1;
  min-width: 0;
}

.er-banner-badge {
  font-size: 10px;
  font-weight: 800;
  color: #B91C1C;
  background-color: #FFFFFF;
  padding: 2px 7px;
  border-radius: 999px;
  flex-shrink: 0;
}

.er-banner-title {
  font-size: 13px;
  font-weight: 700;
  color: #FFFFFF;
}

.er-banner-exit {
  font-size: 12px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: rgba(255, 255, 255, 0.22);
  padding: 4px 10px;
  border-radius: 999px;
  flex-shrink: 0;
  cursor: pointer;
}

.loading-card {
  text-align: center;
  padding: 24px 12px;
}

.loading-text {
  font-size: 13px;
  color: var(--text-secondary);
}

.er-hero-card {
  background: linear-gradient(135deg, #0A4D46 0%, #0F766E 60%, #158B80 100%);
  border-radius: 16px;
  padding: 15px 15px 13px;
  margin-bottom: 10px;
  color: #FFFFFF;
  box-shadow: 0 8px 20px rgba(10, 77, 70, 0.2);
}

.hero-top-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.hero-identity {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  min-width: 0;
}

.hero-avatar {
  width: 44px;
  height: 44px;
  border-radius: 999px;
  background-color: rgba(255, 255, 255, 0.2);
  border: 1.5px solid rgba(255, 255, 255, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.hero-avatar-text {
  font-size: 18px;
  font-weight: 800;
  color: #FFFFFF;
}

.hero-title-col {
  flex: 1;
  min-width: 0;
}

.hero-name-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.hero-name {
  font-size: 20px;
  font-weight: 800;
  color: #FFFFFF;
}

.hero-pill {
  font-size: 10px;
  font-weight: 700;
  color: #E6FAF7;
  background-color: rgba(255, 255, 255, 0.18);
  padding: 2px 7px;
  border-radius: 999px;
}

.hero-meta {
  display: block;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.85);
  margin-top: 3px;
}

.hero-switch-btn {
  background-color: rgba(255, 255, 255, 0.2);
  border: 1px solid rgba(255, 255, 255, 0.35);
  border-radius: 999px;
  padding: 4px 10px;
  flex-shrink: 0;
  cursor: pointer;
}

.hero-switch-text {
  font-size: 11px;
  font-weight: 700;
  color: #FFFFFF;
}

.er-id-badge {
  font-size: 10px;
  font-weight: 800;
  color: #0A4D46;
  background-color: #FFFFFF;
  padding: 2px 8px;
  border-radius: 999px;
  flex-shrink: 0;
}

.hero-time {
  display: block;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.72);
  margin-top: 8px;
}

.hero-stats-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.18);
}

.hero-stat-cell {
  background-color: rgba(255, 255, 255, 0.12);
  border-radius: 10px;
  padding: 7px 6px;
  text-align: center;
}

.hero-stat-cell.is-alert {
  background-color: rgba(220, 38, 38, 0.88);
}

.hero-stat-num {
  display: block;
  font-size: 16px;
  font-weight: 800;
  color: #FFFFFF;
  line-height: 1.2;
}

.hero-stat-label {
  display: block;
  font-size: 10px;
  color: rgba(255, 255, 255, 0.88);
  margin-top: 2px;
}

.allergy-banner {
  border-radius: 14px;
  padding: 12px 14px;
  margin-bottom: 10px;
  border: 2px solid transparent;
}

.allergy-banner.is-danger {
  background-color: #FEF2F2;
  border-color: #DC2626;
}

.allergy-banner.is-safe {
  background-color: #EDF8F4;
  border-color: #86D1B8;
}

.allergy-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.allergy-title {
  font-size: 15px;
  font-weight: 800;
}

.allergy-banner.is-danger .allergy-title {
  color: #B91C1C;
}

.allergy-banner.is-safe .allergy-title {
  color: #0D7A6F;
}

.allergy-count {
  font-size: 11px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: #DC2626;
  padding: 2px 8px;
  border-radius: 999px;
}

.allergy-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.allergy-item-pill {
  font-size: 13px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: #C62828;
  padding: 4px 10px;
  border-radius: 8px;
}

.allergy-safe-text {
  font-size: 12px;
  font-weight: 600;
  color: #0A4D46;
}

.er-section {
  margin-bottom: 10px;
}

.sec-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.sec-title {
  display: block;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 8px;
}

.sec-count {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
}

.chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 6px;
}

.chronic-pill {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 3px 10px;
  border-radius: 999px;
}

.special-banner {
  display: block;
  font-size: 12px;
  font-weight: 700;
  color: #B45309;
  background-color: #FEF3C7;
  padding: 6px 10px;
  border-radius: 8px;
  margin-top: 4px;
}

.profile-note {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 6px;
}

.er-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.er-list-row {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 8px 10px;
  border-radius: 10px;
  background-color: #F7FBFA;
  border: 1px solid #E3EFEC;
  cursor: pointer;
}

.er-row-main {
  flex: 1;
  min-width: 0;
}

.er-row-top {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.er-slot-tag {
  font-size: 11px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 1px 7px;
  border-radius: 6px;
}

.er-med-name {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.er-dose-tag {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 1px 7px;
  border-radius: 999px;
}

.er-row-sub {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 3px;
}

.er-status-tag {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  flex-shrink: 0;
}

.er-status-tag.is-done {
  background-color: var(--status-safe-bg);
  color: var(--status-safe);
}

.er-status-tag.is-pending {
  background-color: #EEF3F1;
  color: var(--text-secondary);
}

.empty-note {
  font-size: 12px;
  color: var(--text-muted);
}

.er-sticky-bar {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 60;
  background-color: #FFFFFF;
  border-top: 1px solid var(--border-line);
  padding: 10px 14px calc(10px + env(safe-area-inset-bottom));
  display: flex;
  align-items: center;
  gap: 8px;
  box-shadow: 0 -4px 16px rgba(17, 24, 22, 0.08);
}

/* #ifdef H5 */
.er-sticky-bar {
  left: 50%;
  right: auto;
  transform: translateX(-50%);
  width: 100%;
  max-width: var(--app-max-width, 100%);
}
/* #endif */

.er-sec-ops {
  display: flex;
  gap: 6px;
  flex-shrink: 0;
}

.er-mini-btn {
  height: 40px;
  line-height: 38px;
  font-size: 12px;
  padding: 0 10px;
}

.er-copy-btn {
  flex: 1;
  height: 40px;
  line-height: 40px;
  font-size: 14px;
}

.modal-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1200;
  background-color: rgba(17, 24, 22, 0.56);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.modal-card {
  width: 100%;
  max-width: 460px;
  background-color: #FFFFFF;
  border-radius: 14px;
  padding: 16px;
  box-shadow: 0 12px 32px rgba(17, 24, 22, 0.2);
}

.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.modal-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.modal-close {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  cursor: pointer;
}

.preview-scroll {
  max-height: 52vh;
  background-color: #F6FAF9;
  border: 1px solid #D9E6E2;
  border-radius: 10px;
  padding: 10px 12px;
  box-sizing: border-box;
  margin-bottom: 12px;
}

.preview-code-text {
  display: block;
  font-size: 12px;
  line-height: 1.65;
  color: var(--text-main);
  white-space: pre-wrap;
}

.modal-actions {
  display: flex;
  gap: 8px;
}

.modal-act-btn {
  flex: 1;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
}

/* 急诊超大字出示模式 */
.is-er-large .hero-name {
  font-size: 26px;
}

.is-er-large .hero-stat-num {
  font-size: 19px;
}

.is-er-large .allergy-title {
  font-size: 18px;
}

.is-er-large .allergy-item-pill {
  font-size: 16px;
  padding: 6px 12px;
}

.is-er-large .sec-title,
.is-er-large .er-med-name {
  font-size: 17px;
}

.is-er-large .er-row-sub,
.is-er-large .hero-meta,
.is-er-large .chronic-pill,
.is-er-large .special-banner {
  font-size: 14px;
}

.is-er-large .er-copy-btn {
  height: 46px;
  line-height: 46px;
  font-size: 16px;
}
</style>
