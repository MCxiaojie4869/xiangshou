<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { listHealthProfilesApi } from "@/api/healthProfile";
import { listMedicinesApi } from "@/api/medicine";
import {
  checkinPlanApi,
  createPlanApi,
  deletePlanApi,
  getTodayPlansApi,
  updatePlanApi,
} from "@/api/plans";
import { resolveMediaUrl } from "@/api/request";
import type {
  HealthProfileOut,
  MedicationPlanOut,
  MedicineListItem,
  TodayPlansSummaryOut,
} from "@/api/types";
import EmptyState from "@/components/EmptyState.vue";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import MedicineAvatar from "@/components/MedicineAvatar.vue";
import MedicinePhotoAnnotator from "@/components/MedicinePhotoAnnotator.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import { PRESET_UNITS, formatQty } from "@/utils/format";
import { goHomeFallback, shouldShowHomeFallback } from "@/utils/nav";

const userStore = useUserStore();
const medicineStore = useMedicineStore();
const uiStore = useUiStore();

const TIME_SLOT_PRESETS = ["08:00", "12:30", "18:00", "21:30"];
const FREQUENCY_PRESETS = ["每日一次", "每日两次", "每日三次", "隔日一次"];

const ready = ref(false);
const showHomeFallback = ref(false);
const loading = ref(false);
const showPaused = ref(false);
const activeScope = ref<"mine" | "family">("mine");
const summary = ref<TodayPlansSummaryOut | null>(null);
const checkingId = ref<number | null>(null);
const confirmCheckinPlan = ref<MedicationPlanOut | null>(null);

const showAddModal = ref(false);
const creating = ref(false);
const medicines = ref<MedicineListItem[]>([]);
const profiles = ref<HealthProfileOut[]>([]);

const form = reactive({
  medId: 0,
  patientProfileId: null as number | null,
  title: "",
  doseAmount: "1",
  doseUnit: "片",
  timeSlot: "08:00",
  frequency: "每日一次",
  note: "",
});

const selectableProfiles = computed<HealthProfileOut[]>(() => {
  if (userStore.isAdmin) return profiles.value;
  return profiles.value.filter(
    (hp) => hp.is_managed || hp.user_id === userStore.user?.id,
  );
});

const scopeTotals = computed(() => {
  const s = summary.value;
  if (!s) return { total: 0, completed: 0 };
  if (activeScope.value === "mine") {
    return {
      total: s.actionable_total ?? s.total_active,
      completed: s.actionable_completed ?? s.completed_count,
    };
  }
  return { total: s.total_active, completed: s.completed_count };
});

const progressPercent = computed(() => {
  if (scopeTotals.value.total <= 0) return 0;
  return Math.round(
    (scopeTotals.value.completed / scopeTotals.value.total) * 100,
  );
});

const visiblePlans = computed<MedicationPlanOut[]>(() => {
  const all = summary.value?.plans || [];
  if (activeScope.value === "mine") {
    return all.filter((p) => p.can_checkin);
  }
  return all;
});

function planCheckinBtnText(plan: MedicationPlanOut): string {
  if (checkingId.value === plan.id) return "记录中...";
  return plan.ownership_type === "managed"
    ? "协助用药打卡（自动扣库存）"
    : "用药打卡（自动扣库存）";
}

function planDoneText(plan: MedicationPlanOut): string {
  if (plan.ownership_type === "managed" && plan.checked_in_by_name) {
    return `已由 ${plan.checked_in_by_name} 协助打卡 ✓`;
  }
  return "今日已完成 ✓";
}

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  showHomeFallback.value = shouldShowHomeFallback();
  ready.value = true;
  await loadAll();
});

async function loadAll(): Promise<void> {
  loading.value = true;
  try {
    const [planData, medList, profileList] = await Promise.all([
      getTodayPlansApi(showPaused.value),
      listMedicinesApi({}).catch(() => [] as MedicineListItem[]),
      listHealthProfilesApi().catch(() => [] as HealthProfileOut[]),
    ]);
    summary.value = planData;
    medicines.value = medList;
    profiles.value = profileList;
    if (form.medId === 0 && medList.length > 0) {
      selectMedicine(medList[0]);
    }
  } catch {
    // error toast handled by request wrapper
  } finally {
    loading.value = false;
  }
}

function goMedicineDetail(medId: number): void {
  uni.navigateTo({ url: `/pages/medicine-detail/index?id=${medId}` });
}

function selectMedicine(med: MedicineListItem): void {
  form.medId = med.id;
  if (med.unit) {
    form.doseUnit = med.unit;
  }
}

function openAddModal(): void {
  if (medicines.value.length === 0) {
    uni.showToast({ title: "请先往药箱录入至少一种药品", icon: "none" });
    return;
  }
  if (form.medId === 0 && medicines.value.length > 0) {
    selectMedicine(medicines.value[0]);
  }
  const selfProfile = profiles.value.find(
    (hp) => !hp.is_managed && hp.user_id === userStore.user?.id,
  );
  if (selfProfile && form.patientProfileId === null) {
    form.patientProfileId = selfProfile.id;
  }
  showAddModal.value = true;
}

async function submitNewPlan(): Promise<void> {
  if (!form.medId) {
    uni.showToast({ title: "请选择关联药品", icon: "none" });
    return;
  }
  const dose = Number(form.doseAmount);
  if (!Number.isFinite(dose) || dose <= 0) {
    uni.showToast({ title: "每次用量必须大于 0", icon: "none" });
    return;
  }
  creating.value = true;
  try {
    await createPlanApi({
      med_id: form.medId,
      patient_profile_id: form.patientProfileId,
      title: form.title.trim() || null,
      dose_amount: dose,
      dose_unit: form.doseUnit.trim() || null,
      time_slot: form.timeSlot.trim() || "08:00",
      frequency: form.frequency.trim() || "每日一次",
      note: form.note.trim() || null,
    });
    showAddModal.value = false;
    form.title = "";
    form.note = "";
    uni.showToast({ title: "用药计划已添加", icon: "success" });
    await loadAll();
  } catch {
    // handled in request wrapper
  } finally {
    creating.value = false;
  }
}

async function executeCheckin(
  plan: MedicationPlanOut,
  deductStock: boolean,
): Promise<void> {
  checkingId.value = plan.id;
  try {
    const res = await checkinPlanApi(plan.id, { deduct_stock: deductStock });
    uni.showToast({ title: res.message, icon: "none", duration: 2400 });
    await Promise.all([loadAll(), medicineStore.refreshHome()]);
  } catch {
    // handled in request wrapper
  } finally {
    checkingId.value = null;
  }
}

function proceedCheckin(plan: MedicationPlanOut): void {
  if (plan.medicine_available_qty + 1e-9 < plan.dose_amount) {
    uni.showModal({
      title: "在库余量不足",
      content: `「${plan.medicine_name}」当前未过期余量仅 ${formatQty(plan.medicine_available_qty)} ${plan.medicine_unit || ""}，少于计划用量（${formatQty(plan.dose_amount)} ${plan.dose_unit}）。是否仅记录今天已用药（不扣库存）？`,
      confirmText: "仅记已用药",
      success: (res) => {
        if (res.confirm) {
          executeCheckin(plan, false);
        }
      },
    });
    return;
  }
  executeCheckin(plan, true);
}

function handleCheckin(plan: MedicationPlanOut): void {
  if (!plan.is_active || plan.checked_in_today || !plan.can_checkin) return;
  if (plan.medicine_image_url) {
    confirmCheckinPlan.value = plan;
    return;
  }
  proceedCheckin(plan);
}

function confirmCheckinWithPhoto(): void {
  const plan = confirmCheckinPlan.value;
  confirmCheckinPlan.value = null;
  if (plan) {
    proceedCheckin(plan);
  }
}

async function togglePlanActive(plan: MedicationPlanOut): Promise<void> {
  try {
    await updatePlanApi(plan.id, { is_active: !plan.is_active });
    uni.showToast({
      title: plan.is_active ? "已暂停该计划" : "已恢复该计划",
      icon: "none",
    });
    await loadAll();
  } catch {
    // handled
  }
}

function confirmDeletePlan(plan: MedicationPlanOut): void {
  uni.showModal({
    title: "删除用药计划",
    content: `确定要删除「${plan.title}」吗？历史流水与药品库存不会受影响。`,
    confirmColor: "#A61B1B",
    success: async (res) => {
      if (!res.confirm) return;
      try {
        await deletePlanApi(plan.id);
        uni.showToast({ title: "计划已删除", icon: "success" });
        await loadAll();
      } catch {
        // handled
      }
    },
  });
}

async function toggleShowPaused(): Promise<void> {
  showPaused.value = !showPaused.value;
  await loadAll();
}
</script>

<template>
  <view
    v-if="ready"
    class="page-shell plans-page"
    :class="{ 'is-care-mode': uiStore.careMode }"
  >
    <view class="top-bar">
      <text
        v-if="showHomeFallback"
        class="back-link"
        @click="goHomeFallback()"
      >
        ⌂ 回首页
      </text>
      <text v-else class="top-caption">每日提醒与依从打卡</text>
      <button class="btn-primary add-btn xs-pressable" @click="openAddModal">
        + 新增计划
      </button>
    </view>

    <!-- 权限视角切换栏 -->
    <view class="scope-tabs xs-fade-up">
      <view
        class="scope-tab"
        :class="{ 'is-active': activeScope === 'mine' }"
        @click="activeScope = 'mine'"
      >
        <text>我的 / 代管计划</text>
      </view>
      <view
        class="scope-tab"
        :class="{ 'is-active': activeScope === 'family' }"
        @click="activeScope = 'family'"
      >
        <text>全家计划</text>
      </view>
    </view>

    <!-- 今日用药进度汇总卡 -->
    <view class="card progress-card xs-fade-up">
      <view class="progress-head">
        <view>
          <text class="progress-title">今日用药打卡</text>
          <text class="progress-sub">
            {{
              scopeTotals.total > 0
                ? `已完成 ${scopeTotals.completed} / ${scopeTotals.total} 项 · 本人计划仅本人打卡，老人/儿童代管计划可协助打卡`
                : "本人计划仅本人打卡 · 老人/儿童代管计划家人可协助打卡"
            }}
          </text>
        </view>
        <text class="progress-ratio">
          {{ scopeTotals.completed }}/{{ scopeTotals.total }}
        </text>
      </view>
      <view class="progress-track">
        <view
          class="progress-fill"
          :style="{ width: `${progressPercent}%` }"
        />
      </view>
      <view class="progress-foot">
        <text class="toggle-paused" @click="toggleShowPaused">
          {{ showPaused ? "隐藏已暂停计划" : "查看已暂停计划 ›" }}
        </text>
      </view>
    </view>

    <!-- 计划列表 -->
    <view v-if="loading && visiblePlans.length === 0" class="loading-box">
      <text class="loading-text">正在加载每日用药计划...</text>
    </view>

    <EmptyState
      v-else-if="visiblePlans.length === 0"
      title="还没有每日用药计划"
      description="点击右上角「+ 新增计划」，为本人或老人/宝宝设置每日用药提醒与自动扣库"
      action-text="立即新增一个"
      @action="openAddModal"
    />

    <view v-else class="plan-list">
      <view
        v-for="plan in visiblePlans"
        :key="plan.id"
        class="card plan-card xs-fade-up"
        :class="{ 'is-done': plan.checked_in_today, 'is-paused': !plan.is_active }"
      >
        <view class="plan-top">
          <view class="plan-badges">
            <text class="slot-badge">{{ plan.time_slot }}</text>
            <text class="freq-badge">{{ plan.frequency }}</text>
            <text v-if="plan.patient_name" class="patient-badge">
              {{ plan.patient_name }}
            </text>
            <text
              v-if="plan.ownership_type === 'managed'"
              class="assist-badge"
            >
              代管可协助
            </text>
          </view>
          <text class="streak-pill">
            已坚持 {{ plan.streak_days }} 天
          </text>
        </view>

        <text class="plan-title">{{ plan.title }}</text>

        <view
          class="med-link-row"
          @click="goMedicineDetail(plan.med_id)"
        >
          <MedicineAvatar
            :image-url="plan.medicine_image_url"
            :category="plan.medicine_category"
            :pin-count="plan.medicine_photo_annotations?.length || 0"
            size="sm"
          />
          <view class="med-info-col">
            <text class="med-name-line">{{ plan.medicine_name }}</text>
            <text class="med-meta-line">
              每次 {{ formatQty(plan.dose_amount) }} {{ plan.dose_unit }} · {{ plan.medicine_location }}
            </text>
          </view>
          <text class="med-stock-text">
            余 {{ formatQty(plan.medicine_available_qty) }} {{ plan.medicine_unit || plan.dose_unit }} ›
          </text>
        </view>

        <view
          v-if="(plan.medicine_photo_annotations?.length ?? 0) > 0"
          class="plan-pin-row"
        >
          <text
            v-for="pin in (plan.medicine_photo_annotations || []).slice(0, 2)"
            :key="pin.id"
            class="med-pin-chip"
            :class="`pin-tone-${pin.color || 'red'}`"
          >
            📌 {{ pin.label }}
          </text>
        </view>

        <text v-if="plan.note" class="plan-note">嘱咐：{{ plan.note }}</text>

        <view class="plan-actions">
          <view v-if="!plan.is_active" class="paused-pill">
            <text>已暂停</text>
          </view>
          <view v-else-if="plan.checked_in_today" class="done-pill">
            <text>{{ planDoneText(plan) }}</text>
          </view>
          <view v-else-if="!plan.can_checkin" class="readonly-pill">
            <text>{{ plan.checkin_hint || "仅限本人打卡" }}</text>
          </view>
          <button
            v-else
            class="btn-primary checkin-btn xs-pressable"
            :disabled="checkingId === plan.id"
            @click="handleCheckin(plan)"
          >
            {{ planCheckinBtnText(plan) }}
          </button>

          <view v-if="plan.can_manage" class="plan-ops">
            <text class="op-link" @click="togglePlanActive(plan)">
              {{ plan.is_active ? "暂停" : "恢复" }}
            </text>
            <text class="op-link op-danger" @click="confirmDeletePlan(plan)">
              删除
            </text>
          </view>
        </view>
      </view>
    </view>

    <MedicalDisclaimer variant="compact" />

    <!-- 新增用药计划弹窗 -->
    <view
      v-if="showAddModal"
      class="modal-mask xs-mask-in"
      @click="showAddModal = false"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">新增每日用药计划</text>

        <view class="field-group">
          <text class="field-label">选择药箱内药品 *</text>
          <scroll-view class="chip-scroll" scroll-x :show-scrollbar="false">
            <view class="chip-row">
              <text
                v-for="med in medicines"
                :key="med.id"
                class="select-chip"
                :class="{ 'is-active': form.medId === med.id }"
                @click="selectMedicine(med)"
              >
                {{ med.name }}
              </text>
            </view>
          </scroll-view>
        </view>

        <view v-if="selectableProfiles.length > 0" class="field-group">
          <text class="field-label">关联用药人（本人 / 代管成员）</text>
          <scroll-view class="chip-scroll" scroll-x :show-scrollbar="false">
            <view class="chip-row">
              <text
                class="select-chip"
                :class="{ 'is-active': form.patientProfileId === null }"
                @click="form.patientProfileId = null"
              >
                不指定
              </text>
              <text
                v-for="hp in selectableProfiles"
                :key="hp.id"
                class="select-chip"
                :class="{ 'is-active': form.patientProfileId === hp.id }"
                @click="form.patientProfileId = hp.id"
              >
                {{ hp.name }}
              </text>
            </view>
          </scroll-view>
        </view>

        <view class="field-group">
          <text class="field-label">计划名称（选填，不填自动生成）</text>
          <input
            v-model="form.title"
            class="field-input"
            type="text"
            placeholder="例如：每日早餐后降压药"
          />
        </view>

        <view class="row-2">
          <view class="field-group flex-1">
            <text class="field-label">每次用量 *</text>
            <input
              v-model="form.doseAmount"
              class="field-input"
              type="digit"
              placeholder="1"
            />
          </view>
          <view class="field-group flex-1">
            <text class="field-label">单位 *</text>
            <input
              v-model="form.doseUnit"
              class="field-input"
              type="text"
              placeholder="片 / 袋"
            />
          </view>
        </view>

        <view class="preset-grid">
          <text
            v-for="u in PRESET_UNITS"
            :key="u"
            class="mini-chip"
            :class="{ 'is-active': form.doseUnit === u }"
            @click="form.doseUnit = u"
          >
            {{ u }}
          </text>
        </view>

        <view class="field-group">
          <text class="field-label">提醒时段</text>
          <view class="preset-grid">
            <text
              v-for="slot in TIME_SLOT_PRESETS"
              :key="slot"
              class="mini-chip"
              :class="{ 'is-active': form.timeSlot === slot }"
              @click="form.timeSlot = slot"
            >
              {{ slot }}
            </text>
          </view>
        </view>

        <view class="field-group">
          <text class="field-label">服药频次</text>
          <view class="preset-grid">
            <text
              v-for="freq in FREQUENCY_PRESETS"
              :key="freq"
              class="mini-chip"
              :class="{ 'is-active': form.frequency === freq }"
              @click="form.frequency = freq"
            >
              {{ freq }}
            </text>
          </view>
        </view>

        <view class="field-group">
          <text class="field-label">服药嘱咐（选填）</text>
          <input
            v-model="form.note"
            class="field-input"
            type="text"
            placeholder="例如：饭后温水送服"
          />
        </view>

        <view class="modal-actions">
          <button
            class="btn-outline modal-btn"
            @click="showAddModal = false"
          >
            取消
          </button>
          <button
            class="btn-primary modal-btn"
            :disabled="creating"
            @click="submitNewPlan"
          >
            {{ creating ? "保存中..." : "保存计划" }}
          </button>
        </view>
      </view>
    </view>

    <!-- 打卡前实物对照确认弹窗 -->
    <view
      v-if="confirmCheckinPlan"
      class="modal-mask xs-mask-in"
      @click="confirmCheckinPlan = null"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title" style="margin-bottom: 4px">取药实物对照确认</text>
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
        <view class="modal-actions">
          <button
            class="btn-outline modal-btn"
            @click="confirmCheckinPlan = null"
          >
            取消
          </button>
          <button
            class="btn-primary modal-btn xs-pressable"
            @click="confirmCheckinWithPhoto"
          >
            确认是这盒药，完成打卡
          </button>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.plans-page {
  padding-bottom: 36px;
}

.top-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.back-link {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
  cursor: pointer;
}

.top-caption {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.add-btn {
  height: 34px;
  line-height: 34px;
  font-size: 13px;
  padding: 0 12px;
}

.scope-tabs {
  display: flex;
  background-color: #E8F0ED;
  border-radius: 10px;
  padding: 4px;
  gap: 4px;
  margin-bottom: 10px;
}

.scope-tab {
  flex: 1;
  height: 34px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  cursor: pointer;
}

.scope-tab.is-active {
  background-color: #FFFFFF;
  color: var(--color-primary-dark);
  box-shadow: 0 1px 4px rgba(17, 24, 22, 0.08);
}

.progress-card {
  margin-bottom: 12px;
  border: 1px solid #C6E2DA;
  background: linear-gradient(135deg, #F0FAF7 0%, #FFFFFF 100%);
}

.progress-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.progress-title {
  display: block;
  font-size: 16px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.progress-sub {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.progress-ratio {
  font-size: 20px;
  font-weight: 800;
  color: var(--color-primary);
  flex-shrink: 0;
}

.progress-track {
  height: 8px;
  background-color: #DCECE7;
  border-radius: 999px;
  overflow: hidden;
  margin-bottom: 8px;
}

.progress-fill {
  height: 100%;
  background-color: var(--color-primary);
  border-radius: 999px;
  transition: width 0.25s ease;
}

.progress-foot {
  display: flex;
  justify-content: flex-end;
}

.toggle-paused {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  cursor: pointer;
}

.loading-box {
  padding: 36px 0;
  text-align: center;
}

.loading-text {
  font-size: 13px;
  color: var(--text-muted);
}

.plan-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 12px;
}

.plan-card.is-done {
  border-color: #B7DCD4;
  background-color: #F7FCFA;
}

.plan-card.is-paused {
  opacity: 0.72;
}

.plan-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}

.plan-badges {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  flex: 1;
  min-width: 0;
  gap: 5px;
}

.slot-badge {
  font-size: 11px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 2px 8px;
  border-radius: 999px;
  white-space: nowrap;
  flex-shrink: 0;
}

.freq-badge {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary);
  background-color: #EEF3F1;
  padding: 2px 7px;
  border-radius: 999px;
  white-space: nowrap;
  flex-shrink: 0;
}

.patient-badge {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
  white-space: nowrap;
  flex-shrink: 0;
}

.streak-pill {
  font-size: 11px;
  font-weight: 700;
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
  padding: 2px 8px;
  border-radius: 999px;
  white-space: nowrap;
  flex-shrink: 0;
}

.plan-title {
  display: block;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 6px;
}

.med-link-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background-color: #F6F9F8;
  border: 1px solid #E2ECE8;
  border-radius: 10px;
  padding: 8px 10px;
  margin-bottom: 6px;
  cursor: pointer;
}

.med-info-col {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.med-name-line {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.med-meta-line {
  font-size: 11.5px;
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.med-stock-text {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
  white-space: nowrap;
  flex-shrink: 0;
}

.plan-note {
  display: block;
  font-size: 12px;
  color: var(--text-muted);
  margin-bottom: 8px;
}

.plan-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 10px;
  margin-top: 6px;
}

.checkin-btn {
  flex: 1;
  min-width: 148px;
  height: auto;
  min-height: 38px;
  line-height: 1.3;
  padding: 8px 10px;
  font-size: 12.5px;
  white-space: nowrap;
}

.done-pill {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  background-color: var(--status-safe-bg);
  color: var(--status-safe);
  border: 1px solid #B7DCD4;
  border-radius: 10px;
  min-height: 38px;
  line-height: 1.35;
  padding: 7px 10px;
  font-size: 13px;
  font-weight: 700;
}

.paused-pill {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  background-color: #EEF1F0;
  color: var(--text-muted);
  border-radius: 10px;
  min-height: 38px;
  line-height: 1.35;
  padding: 7px 10px;
  font-size: 13px;
  font-weight: 600;
}

.readonly-pill {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  background-color: #F4F7F6;
  border: 1px dashed #CBD9D4;
  color: var(--text-secondary);
  border-radius: 10px;
  min-height: 38px;
  line-height: 1.35;
  font-size: 12px;
  font-weight: 600;
  padding: 7px 10px;
}

.assist-badge {
  font-size: 10px;
  font-weight: 700;
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
  padding: 2px 7px;
  border-radius: 999px;
}

.plan-ops {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.op-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary-dark);
  padding: 4px 8px;
  border-radius: 8px;
  background-color: #EEF5F3;
  cursor: pointer;
}

.op-danger {
  color: var(--status-urgent);
  background-color: #FDF2F2;
}

.modal-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1100;
  background-color: rgba(17, 24, 22, 0.56);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.modal-card {
  width: 100%;
  max-width: 440px;
  max-height: 88vh;
  overflow-y: auto;
  background-color: #FFFFFF;
  border-radius: 14px;
  padding: 18px;
  box-shadow: 0 12px 32px rgba(17, 24, 22, 0.18);
}

.modal-title {
  display: block;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 12px;
}

.field-group {
  margin-bottom: 10px;
}

.field-label {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 5px;
}

.field-input {
  width: 100%;
  height: 38px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 10px;
  font-size: 13px;
}

.row-2 {
  display: flex;
  gap: 10px;
}

.flex-1 {
  flex: 1;
}

.chip-scroll {
  width: 100%;
  white-space: nowrap;
}

.chip-row {
  display: inline-flex;
  flex-wrap: nowrap;
  gap: 8px;
}

.select-chip {
  display: inline-block;
  flex-shrink: 0;
  white-space: nowrap;
  padding: 5px 11px;
  border-radius: 999px;
  background-color: #F4F7F6;
  border: 1px solid #D9E4E0;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  cursor: pointer;
}

.select-chip.is-active {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
  color: #FFFFFF;
}

.preset-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}

.mini-chip {
  font-size: 12px;
  font-weight: 600;
  padding: 5px 10px;
  border-radius: 8px;
  background-color: #F4F7F6;
  border: 1px solid #D9E4E0;
  color: var(--text-secondary);
  cursor: pointer;
}

.mini-chip.is-active {
  background-color: var(--color-primary-soft);
  border-color: var(--color-primary);
  color: var(--color-primary-dark);
}

.modal-actions {
  display: flex;
  gap: 10px;
  margin-top: 14px;
}

.modal-btn {
  flex: 1;
}

.is-care-mode .progress-title,
.is-care-mode .plan-title {
  font-size: 19px;
}

.is-care-mode .progress-sub,
.is-care-mode .med-info-text,
.is-care-mode .med-stock-text,
.is-care-mode .plan-note {
  font-size: 15px;
}

.is-care-mode .plan-actions {
  flex-direction: column;
  align-items: stretch;
}

.is-care-mode .plan-ops {
  justify-content: flex-end;
}

.is-care-mode .checkin-btn,
.is-care-mode .done-pill,
.is-care-mode .paused-pill,
.is-care-mode .readonly-pill {
  min-height: 46px;
  line-height: 1.35;
  padding: 10px 14px;
  font-size: 16px;
}

.is-care-mode .scope-tab {
  height: 42px;
  font-size: 16px;
}

.plan-pin-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-bottom: 6px;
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

.checkin-modal-meta {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--color-primary-dark);
  margin-bottom: 10px;
}
</style>
