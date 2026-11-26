<script setup lang="ts">
import { computed, ref } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";
import { getEmergencyCardApi, listHealthProfilesApi } from "@/api/healthProfile";
import type { EmergencyCardOut, HealthProfileOut } from "@/api/types";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import { formatDateTime, formatQty } from "@/utils/format";

const userStore = useUserStore();
const uiStore = useUiStore();

const ready = ref(false);
const loading = ref(false);
const profiles = ref<HealthProfileOut[]>([]);
const selectedProfileId = ref<number | null>(null);
const routeProfileId = ref<number | null>(null);
const card = ref<EmergencyCardOut | null>(null);
const erShowMode = ref(false);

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

function goBack(): void {
  uni.navigateBack({
    fail: () => {
      uni.reLaunch({ url: "/pages/home/index" });
    },
  });
}
</script>

<template>
  <view
    v-if="ready"
    class="page-shell er-page"
    :class="{ 'is-er-large': erShowMode || uiStore.careMode }"
  >
    <view class="nav-top-row">
      <text class="nav-back-text" @click="goBack">‹ 返回</text>
      <view
        class="er-mode-pill xs-pressable"
        :class="{ 'is-on': erShowMode }"
        @click="erShowMode = !erShowMode"
      >
        <text class="er-mode-text">
          {{ erShowMode ? "✓ 急诊大字出示中" : "急诊超大字出示" }}
        </text>
      </view>
    </view>

    <!-- 成员切换栏 -->
    <view v-if="profiles.length > 0" class="member-bar xs-fade-up">
      <text class="member-bar-label">切换成员：</text>
      <view class="member-chip-row">
        <view
          v-for="p in profiles"
          :key="p.id"
          class="member-chip xs-pressable"
          :class="{ 'is-active': selectedProfileId === p.id }"
          @click="selectMember(p)"
        >
          <text class="member-chip-name">{{ p.name }}</text>
          <text v-if="p.allergies.length > 0" class="member-chip-alert">敏</text>
        </view>
      </view>
    </view>

    <view v-if="loading && !card" class="card loading-card">
      <text class="loading-text">正在汇总患者健康档案与近 7 天用药记录...</text>
    </view>

    <template v-else-if="card">
      <!-- 患者身份速览头卡 -->
      <view class="card identity-card xs-fade-up">
        <view class="identity-head">
          <view class="identity-left">
            <text class="patient-name">{{ card.profile.name }}</text>
            <text class="patient-rel-pill">{{ card.profile.relation }}</text>
            <text class="patient-group-pill">{{ card.profile.age_group }}</text>
          </view>
          <text class="er-badge">就医速览卡</text>
        </view>
        <text class="identity-meta">
          <text v-if="card.profile.gender">{{ card.profile.gender }} · </text>
          <text v-if="card.age_years !== null">{{ card.age_years }} 岁 · </text>
          所属空间：{{ card.family_name }}
        </text>
        <text class="identity-time">
          生成时间：{{ formatDateTime(card.generated_at) }}
        </text>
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

      <!-- 常规在服药计划 -->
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

      <!-- 近 7 天实际服药流水 -->
      <view class="card er-section xs-fade-up" style="animation-delay: 130ms">
        <view class="sec-head">
          <text class="sec-title" style="margin-bottom: 0">近 7 天实际服药记录</text>
          <text class="sec-count">{{ card.recent_intakes_7d.length }} 条</text>
        </view>
        <view v-if="card.recent_intakes_7d.length > 0" class="er-list">
          <view
            v-for="intake in card.recent_intakes_7d"
            :key="intake.log_id"
            class="er-list-row"
            @click="goMedDetail(intake.med_id)"
          >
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

      <!-- 底部行动栏 -->
      <view class="er-actions">
        <button class="btn-primary er-copy-btn xs-pressable" @click="handleCopySummary">
          一键复制摘要发给医生
        </button>
        <button class="btn-outline er-edit-btn xs-pressable" @click="goEditProfiles">
          完善健康档案
        </button>
      </view>
    </template>

    <MedicalDisclaimer variant="compact" />
  </view>
</template>

<style scoped>
.er-page {
  padding-bottom: 36px;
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

.er-mode-pill {
  padding: 4px 10px;
  border-radius: 999px;
  background-color: #FFFFFF;
  border: 1px solid #C8DDD7;
  cursor: pointer;
}

.er-mode-pill.is-on {
  background-color: #C62828;
  border-color: #C62828;
}

.er-mode-text {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.er-mode-pill.is-on .er-mode-text {
  color: #FFFFFF;
}

.member-bar {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 10px;
}

.member-bar-label {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-secondary);
}

.member-chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.member-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 11px;
  border-radius: 999px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  cursor: pointer;
}

.member-chip.is-active {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
}

.member-chip-name {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-main);
}

.member-chip.is-active .member-chip-name {
  color: #FFFFFF;
}

.member-chip-alert {
  font-size: 10px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: #C62828;
  padding: 1px 5px;
  border-radius: 999px;
}

.loading-card {
  text-align: center;
  padding: 24px 12px;
}

.loading-text {
  font-size: 13px;
  color: var(--text-secondary);
}

.identity-card {
  margin-bottom: 10px;
  border-left: 4px solid var(--color-primary);
}

.identity-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}

.identity-left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.patient-name {
  font-size: 20px;
  font-weight: 800;
  color: var(--text-main);
}

.patient-rel-pill,
.patient-group-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}

.patient-rel-pill {
  background-color: var(--color-primary-soft);
  color: var(--color-primary-dark);
}

.patient-group-pill {
  background-color: #F2F6F5;
  color: var(--text-secondary);
}

.er-badge {
  font-size: 10px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: var(--color-primary-dark);
  padding: 2px 8px;
  border-radius: 999px;
  flex-shrink: 0;
}

.identity-meta,
.identity-time {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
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
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 10px;
  background-color: #F7FBFA;
  border: 1px solid #E3EFEC;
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

.er-actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 4px;
  margin-bottom: 12px;
}

.er-copy-btn {
  width: 100%;
  height: 44px;
  line-height: 44px;
  font-size: 15px;
}

.er-edit-btn {
  width: 100%;
  height: 40px;
  line-height: 38px;
  font-size: 13px;
}

/* 急诊超大字出示模式 */
.is-er-large .patient-name {
  font-size: 26px;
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
.is-er-large .identity-meta,
.is-er-large .chronic-pill,
.is-er-large .special-banner {
  font-size: 14px;
}

.is-er-large .er-copy-btn {
  height: 50px;
  line-height: 50px;
  font-size: 16px;
}
</style>
