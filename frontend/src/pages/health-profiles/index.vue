<script setup lang="ts">
import { reactive, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import {
  createHealthProfileApi,
  deleteHealthProfileApi,
  listHealthProfilesApi,
  updateHealthProfileApi,
} from "@/api/healthProfile";
import type { HealthProfileOut, TargetGroup } from "@/api/types";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useUserStore } from "@/stores/user";
import { TARGET_GROUPS } from "@/utils/format";
import { goHomeFallback, shouldShowHomeFallback } from "@/utils/nav";

const userStore = useUserStore();

const ALLERGY_PRESETS = [
  "青霉素类",
  "头孢类",
  "磺胺类",
  "阿司匹林",
  "布洛芬/解热镇痛",
  "酒精过敏",
];

const CHRONIC_PRESETS = [
  "高血压",
  "2型糖尿病",
  "哮喘",
  "胃炎/胃溃疡",
  "过敏性鼻炎",
  "冠心病",
];

const SPECIAL_PRESETS = [
  "无特殊",
  "孕期或哺乳期",
  "肝肾功能注意",
  "儿童须按体重/年龄给药",
  "慢病长期规律服药",
];

const ready = ref(false);
const showHomeFallback = ref(false);
const loading = ref(false);
const profiles = ref<HealthProfileOut[]>([]);

// Add / edit modal
const showModal = ref(false);
const editingId = ref<number | null>(null);
const editingIsManaged = ref(true);
const saving = ref(false);
const customAllergyInput = ref("");
const customChronicInput = ref("");

const form = reactive({
  name: "",
  relation: "",
  gender: "男",
  ageGroup: "成人通用" as TargetGroup,
  allergies: [] as string[],
  chronicConditions: [] as string[],
  specialStatus: "无特殊",
  notes: "",
});

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  showHomeFallback.value = shouldShowHomeFallback();
  ready.value = true;
  await loadProfiles();
});

async function loadProfiles(): Promise<void> {
  loading.value = true;
  try {
    profiles.value = await listHealthProfilesApi();
  } finally {
    loading.value = false;
  }
}

function canEditProfile(item: HealthProfileOut): boolean {
  if (item.is_managed) return true;
  if (item.user_id === userStore.user?.id) return true;
  return userStore.isAdmin;
}

function openEmergencyCard(profileId: number): void {
  uni.navigateTo({
    url: `/pages/emergency-card/index?profileId=${profileId}`,
  });
}

function openCreateModal(): void {
  editingId.value = null;
  editingIsManaged.value = true;
  form.name = "";
  form.relation = "家人（代管）";
  form.gender = "男";
  form.ageGroup = "成人通用";
  form.allergies = [];
  form.chronicConditions = [];
  form.specialStatus = "无特殊";
  form.notes = "";
  customAllergyInput.value = "";
  customChronicInput.value = "";
  showModal.value = true;
}

function openEditModal(item: HealthProfileOut): void {
  editingId.value = item.id;
  editingIsManaged.value = item.is_managed;
  form.name = item.name;
  form.relation = item.relation;
  form.gender = item.gender || "未设置";
  form.ageGroup = (item.age_group as TargetGroup) || "成人通用";
  form.allergies = [...item.allergies];
  form.chronicConditions = [...item.chronic_conditions];
  form.specialStatus = item.special_status || "无特殊";
  form.notes = item.notes || "";
  customAllergyInput.value = "";
  customChronicInput.value = "";
  showModal.value = true;
}

function toggleTag(list: string[], value: string): void {
  const idx = list.indexOf(value);
  if (idx >= 0) {
    list.splice(idx, 1);
  } else if (list.length < 12) {
    list.push(value);
  }
}

function addCustomAllergy(): void {
  const val = customAllergyInput.value.trim();
  if (!val) return;
  if (!form.allergies.includes(val) && form.allergies.length < 12) {
    form.allergies.push(val);
  }
  customAllergyInput.value = "";
}

function addCustomChronic(): void {
  const val = customChronicInput.value.trim();
  if (!val) return;
  if (!form.chronicConditions.includes(val) && form.chronicConditions.length < 12) {
    form.chronicConditions.push(val);
  }
  customChronicInput.value = "";
}

async function submitProfile(): Promise<void> {
  const cleanName = form.name.trim();
  const cleanRel = form.relation.trim() || "家人";
  if (!cleanName) {
    uni.showToast({ title: "请输入成员姓名或称呼", icon: "none" });
    return;
  }
  saving.value = true;
  try {
    const payload = {
      name: cleanName,
      relation: cleanRel,
      gender: form.gender === "未设置" ? null : form.gender,
      age_group: form.ageGroup,
      allergies: form.allergies,
      chronic_conditions: form.chronicConditions,
      special_status: form.specialStatus === "无特殊" ? null : form.specialStatus,
      notes: form.notes.trim() || null,
    };
    if (editingId.value === null) {
      await createHealthProfileApi(payload);
      uni.showToast({ title: "已添加家人健康档案", icon: "success" });
    } else {
      await updateHealthProfileApi(editingId.value, payload);
      uni.showToast({ title: "健康档案已更新", icon: "success" });
    }
    showModal.value = false;
    await loadProfiles();
  } catch {
    // handled in wrapper
  } finally {
    saving.value = false;
  }
}

function confirmDelete(item: HealthProfileOut): void {
  uni.showModal({
    title: "删除代管健康档案",
    content: `确定删除「${item.name}」的代管健康档案吗？历史用药流水记录仍会保留名称。`,
    confirmColor: "#A61B1B",
    success: async (res) => {
      if (!res.confirm) return;
      try {
        await deleteHealthProfileApi(item.id);
        uni.showToast({ title: "已删除健康档案", icon: "success" });
        await loadProfiles();
      } catch {
        // handled in wrapper
      }
    },
  });
}

</script>

<template>
  <view v-if="ready" class="page-shell hp-page">
    <view v-if="showHomeFallback" class="nav-back-row">
      <text
        class="nav-back-text"
        @click="goHomeFallback('/pages/family/index')"
      >
        ⌂ 返回我的与家庭
      </text>
    </view>

    <MedicalDisclaimer variant="card" />

    <view class="header-action-card card xs-fade-up">
      <view>
        <view style="display: flex; align-items: center; justify-content: space-between; gap: 8px">
          <text class="header-title">家庭成员健康档案</text>
          <text class="nav-count-text">共 {{ profiles.length }} 份档案</text>
        </view>
        <text class="header-sub">
          可为家中老人、儿童创建代管档案，在取药登记时自动提示过敏与禁忌关注项。
        </text>
      </view>
      <button
        class="btn-primary add-btn xs-pressable"
        @click="openCreateModal"
      >
        + 添加老人/儿童代管档案
      </button>
    </view>

    <view v-if="loading && profiles.length === 0" class="loading-box">
      <text class="loading-text">正在加载家庭健康档案...</text>
    </view>

    <view v-else class="profile-list">
      <view
        v-for="(item, idx) in profiles"
        :key="item.id"
        class="card profile-card xs-fade-up"
        :style="{ animationDelay: `${Math.min(idx, 8) * 40}ms` }"
      >
        <view class="card-top">
          <view class="title-group">
            <text class="person-name">{{ item.name }}</text>
            <text class="rel-pill">{{ item.relation }}</text>
            <text
              v-if="item.user_id === userStore.user?.id"
              class="self-pill"
            >
              我
            </text>
            <text v-if="item.is_managed" class="managed-pill">代管成员</text>
          </view>

          <view class="op-row">
            <text
              class="op-btn op-er"
              @click="openEmergencyCard(item.id)"
            >
              急救卡
            </text>
            <text
              v-if="canEditProfile(item)"
              class="op-btn"
              @click="openEditModal(item)"
            >
              编辑
            </text>
            <text
              v-if="item.is_managed"
              class="op-btn op-danger"
              @click="confirmDelete(item)"
            >
              删除
            </text>
          </view>
        </view>

        <view class="meta-row">
          <text class="meta-tag">{{ item.age_group }}</text>
          <text v-if="item.gender" class="meta-tag">{{ item.gender }}</text>
          <text v-if="item.birth_date" class="meta-tag">生日 {{ item.birth_date }}</text>
          <text v-if="item.special_status" class="special-tag">
            ⚠ {{ item.special_status }}
          </text>
        </view>

        <view class="tag-section">
          <text class="tag-label">药物过敏史：</text>
          <view v-if="item.allergies.length > 0" class="tag-list">
            <text
              v-for="allergy in item.allergies"
              :key="allergy"
              class="allergy-chip"
            >
              {{ allergy }}
            </text>
          </view>
          <text v-else class="empty-val">暂无记录</text>
        </view>

        <view class="tag-section">
          <text class="tag-label">慢病 / 长期关注：</text>
          <view v-if="item.chronic_conditions.length > 0" class="tag-list">
            <text
              v-for="cond in item.chronic_conditions"
              :key="cond"
              class="chronic-chip"
            >
              {{ cond }}
            </text>
          </view>
          <text v-else class="empty-val">暂无记录</text>
        </view>

        <text v-if="item.notes" class="note-line">备注：{{ item.notes }}</text>
      </view>
    </view>

    <!-- 新增 / 编辑健康档案弹窗 -->
    <view
      v-if="showModal"
      class="modal-mask xs-mask-in"
      @click="!saving && (showModal = false)"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">
          {{ editingId === null ? "添加代管健康档案" : "编辑健康档案" }}
        </text>
        <text class="modal-desc">
          {{
            editingIsManaged
              ? "适用于家中不单独使用手机的老人或儿童"
              : "个人档案与您的个人资料实时联动"
          }}
        </text>

        <view class="form-row-two">
          <view class="field-group flex-1">
            <text class="field-label">姓名 / 称呼 *</text>
            <input
              v-model="form.name"
              class="modal-input"
              type="text"
              maxlength="50"
              placeholder="如：张爷爷 / 乐乐"
            />
          </view>
          <view class="field-group flex-1">
            <text class="field-label">家庭关系 *</text>
            <input
              v-model="form.relation"
              class="modal-input"
              type="text"
              maxlength="30"
              placeholder="如：爷爷（代管）"
            />
          </view>
        </view>

        <view class="field-group">
          <text class="field-label">适用人群分类</text>
          <view class="chip-wrap">
            <text
              v-for="grp in TARGET_GROUPS"
              :key="grp"
              class="select-chip"
              :class="{ 'is-active': form.ageGroup === grp }"
              @click="form.ageGroup = grp"
            >
              {{ grp }}
            </text>
          </view>
        </view>

        <view class="field-group">
          <text class="field-label">药物过敏史（可多选或补充）</text>
          <view class="chip-wrap">
            <text
              v-for="item in ALLERGY_PRESETS"
              :key="item"
              class="select-chip"
              :class="{ 'is-danger-active': form.allergies.includes(item) }"
              @click="toggleTag(form.allergies, item)"
            >
              {{ item }}
            </text>
            <text
              v-for="extra in form.allergies.filter((a) => !ALLERGY_PRESETS.includes(a))"
              :key="extra"
              class="select-chip is-danger-active"
              @click="toggleTag(form.allergies, extra)"
            >
              {{ extra }} ×
            </text>
          </view>
          <view class="custom-row">
            <input
              v-model="customAllergyInput"
              class="modal-input flex-1"
              type="text"
              placeholder="输入其他过敏药物"
              @confirm="addCustomAllergy"
            />
            <button class="btn-outline mini-add-btn" @click="addCustomAllergy">
              + 添加
            </button>
          </view>
        </view>

        <view class="field-group">
          <text class="field-label">慢病 / 长期关注</text>
          <view class="chip-wrap">
            <text
              v-for="item in CHRONIC_PRESETS"
              :key="item"
              class="select-chip"
              :class="{ 'is-active': form.chronicConditions.includes(item) }"
              @click="toggleTag(form.chronicConditions, item)"
            >
              {{ item }}
            </text>
            <text
              v-for="extra in form.chronicConditions.filter((c) => !CHRONIC_PRESETS.includes(c))"
              :key="extra"
              class="select-chip is-active"
              @click="toggleTag(form.chronicConditions, extra)"
            >
              {{ extra }} ×
            </text>
          </view>
          <view class="custom-row">
            <input
              v-model="customChronicInput"
              class="modal-input flex-1"
              type="text"
              placeholder="输入其他慢病关注"
              @confirm="addCustomChronic"
            />
            <button class="btn-outline mini-add-btn" @click="addCustomChronic">
              + 添加
            </button>
          </view>
        </view>

        <view class="field-group">
          <text class="field-label">特殊生理 / 用药提醒</text>
          <view class="chip-wrap">
            <text
              v-for="sp in SPECIAL_PRESETS"
              :key="sp"
              class="select-chip"
              :class="{ 'is-warn-active': form.specialStatus === sp }"
              @click="form.specialStatus = sp"
            >
              {{ sp }}
            </text>
          </view>
        </view>

        <view class="field-group">
          <text class="field-label">补充用药说明（选填）</text>
          <input
            v-model="form.notes"
            class="modal-input"
            type="text"
            maxlength="255"
            placeholder="例如：需对照医生处方按剂量服用"
          />
        </view>

        <view class="modal-footer">
          <button class="btn-outline modal-btn" @click="showModal = false">
            取消
          </button>
          <button
            class="btn-primary modal-btn xs-pressable"
            :disabled="saving"
            @click="submitProfile"
          >
            {{ saving ? "保存中..." : "保存档案" }}
          </button>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.hp-page {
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

.nav-count-text {
  font-size: 12px;
  color: var(--text-muted);
}

.header-action-card {
  margin-top: 10px;
  margin-bottom: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.header-title {
  display: block;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.header-sub {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.add-btn {
  width: 100%;
  height: 40px;
  line-height: 40px;
  font-size: 13px;
}

.loading-box {
  padding: 40px 0;
  text-align: center;
}

.loading-text {
  font-size: 13px;
  color: var(--text-muted);
}

.profile-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.profile-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.title-group {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.person-name {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.rel-pill {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary);
  background-color: #EEF3F1;
  padding: 2px 8px;
  border-radius: 999px;
}

.self-pill {
  font-size: 10px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 7px;
  border-radius: 6px;
}

.managed-pill {
  font-size: 10px;
  font-weight: 700;
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
  padding: 2px 7px;
  border-radius: 6px;
}

.op-row {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}

.op-btn {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  padding: 2px 8px;
  border-radius: 6px;
  background-color: #EEF5F3;
  cursor: pointer;
}

.op-danger {
  color: var(--status-urgent);
  background-color: #FDF2F2;
}

.op-er {
  color: #B91C1C;
  background-color: #FEE2E2;
}

.meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.meta-tag {
  font-size: 11px;
  color: var(--text-secondary);
  background-color: #F4F7F6;
  padding: 2px 8px;
  border-radius: 6px;
}

.special-tag {
  font-size: 11px;
  font-weight: 600;
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
  padding: 2px 8px;
  border-radius: 6px;
}

.tag-section {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.tag-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.allergy-chip {
  font-size: 11px;
  font-weight: 700;
  color: var(--status-urgent);
  background-color: var(--status-urgent-bg);
  padding: 2px 8px;
  border-radius: 999px;
}

.chronic-chip {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
}

.empty-val {
  font-size: 12px;
  color: var(--text-muted);
}

.note-line {
  font-size: 12px;
  color: var(--text-secondary);
  padding-top: 6px;
  border-top: 1px solid #EEF3F1;
}

.modal-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 95;
  background-color: rgba(17, 24, 22, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.modal-card {
  width: 100%;
  max-width: 460px;
  max-height: 86vh;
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
  margin-bottom: 4px;
}

.modal-desc {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 12px;
}

.form-row-two {
  display: flex;
  gap: 8px;
}

.flex-1 {
  flex: 1;
  min-width: 0;
}

.field-group {
  margin-bottom: 12px;
}

.field-label {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 6px;
}

.modal-input {
  width: 100%;
  height: 38px;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 10px;
  font-size: 13px;
  color: var(--text-main);
  background-color: #F9FBFA;
}

.chip-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.select-chip {
  font-size: 12px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 999px;
  background-color: #F4F7F6;
  border: 1px solid #D9E4E0;
  color: var(--text-secondary);
  cursor: pointer;
}

.select-chip.is-active {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
  color: #FFFFFF;
}

.select-chip.is-danger-active {
  background-color: var(--status-urgent);
  border-color: var(--status-urgent);
  color: #FFFFFF;
}

.select-chip.is-warn-active {
  background-color: var(--status-warning);
  border-color: var(--status-warning);
  color: #FFFFFF;
}

.custom-row {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}

.mini-add-btn {
  height: 38px;
  line-height: 36px;
  font-size: 12px;
  padding: 0 12px;
  flex-shrink: 0;
}

.modal-footer {
  display: flex;
  gap: 10px;
  margin-top: 12px;
}

.modal-btn {
  flex: 1;
}
</style>
