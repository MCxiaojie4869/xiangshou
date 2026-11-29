<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import OptionPickerModal, {
  type PickerOptionItem,
} from "@/components/OptionPickerModal.vue";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import { compressImageToBase64 } from "@/utils/image";
import { goHomeFallback, shouldShowHomeFallback } from "@/utils/nav";

const userStore = useUserStore();
const uiStore = useUiStore();

const PRESET_AVATARS = [
  { label: "青绿守护", url: "/static/avatars/avatar-teal.png" },
  { label: "清新薄荷", url: "/static/avatars/avatar-mint.png" },
  { label: "晴空护航", url: "/static/avatars/avatar-sky.png" },
  { label: "暖阳长辈", url: "/static/avatars/avatar-amber.png" },
  { label: "萌芽宝贝", url: "/static/avatars/avatar-coral.png" },
  { label: "家庭药师", url: "/static/avatars/avatar-doctor.png" },
];

const RELATION_PRESETS = [
  "本人",
  "家庭管家",
  "爸爸",
  "妈妈",
  "配偶",
  "子女",
];

const GENDER_OPTIONS = ["男", "女", "保密", "未设置"];

const ready = ref(false);
const showHomeFallback = ref(false);
const uploadingAvatar = ref(false);
const saving = ref(false);
const showAvatarModal = ref(false);
const showRelationPicker = ref(false);
const initialSnapshot = ref("");

const form = reactive({
  nickname: "",
  avatarUrl: null as string | null,
  relationLabel: "",
  gender: "未设置",
  birthDate: "",
  bio: "",
});

const relationPickerOptions = computed<PickerOptionItem[]>(() =>
  RELATION_PRESETS.map((rel) => ({
    value: rel,
    label: rel,
  })),
);

const previewAvatarChar = computed(() => {
  const nick =
    form.nickname.trim() ||
    userStore.user?.nickname ||
    userStore.user?.username ||
    "箱";
  return nick.slice(0, 1).toUpperCase();
});

const computedAge = computed<number | null>(() => {
  const clean = form.birthDate.trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(clean)) return null;
  const parts = clean.split("-").map((n) => Number(n));
  const now = new Date();
  let age = now.getFullYear() - parts[0];
  if (
    now.getMonth() + 1 < parts[1] ||
    (now.getMonth() + 1 === parts[1] && now.getDate() < parts[2])
  ) {
    age -= 1;
  }
  return age >= 0 && age <= 120 ? age : null;
});

function buildSnapshot(): string {
  return JSON.stringify([
    form.nickname.trim(),
    form.avatarUrl || "",
    form.relationLabel.trim(),
    form.gender,
    form.birthDate.trim(),
    form.bio.trim(),
  ]);
}

const isDirty = computed(
  () => Boolean(initialSnapshot.value) && buildSnapshot() !== initialSnapshot.value,
);

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  showHomeFallback.value = shouldShowHomeFallback();
  ready.value = true;
  try {
    const me = await userStore.fetchMe();
    form.nickname = me.nickname || "";
    form.avatarUrl = me.avatar_url || null;
    form.relationLabel = me.relation_label || "";
    form.gender = me.gender || "未设置";
    form.birthDate = me.birth_date || "";
    form.bio = me.bio || "";
    initialSnapshot.value = buildSnapshot();
  } catch {
    // handled in request wrapper
  }
});

function handleChooseAvatar(): void {
  uni.chooseImage({
    count: 1,
    sizeType: ["compressed"],
    sourceType: ["album", "camera"],
    success: async (res) => {
      const rawPaths = res.tempFilePaths;
      const path = Array.isArray(rawPaths) ? rawPaths[0] : rawPaths;
      if (!path) return;
      uploadingAvatar.value = true;
      try {
        const compressed = await compressImageToBase64(path, 256, 0.78);
        if (compressed.length > 280000) {
          uni.showToast({
            title: "图片体积过大，请换一张更小的图片",
            icon: "none",
          });
          return;
        }
        form.avatarUrl = compressed;
        showAvatarModal.value = false;
      } catch (err) {
        uni.showToast({
          title: err instanceof Error ? err.message : "头像读取失败",
          icon: "none",
        });
      } finally {
        uploadingAvatar.value = false;
      }
    },
  });
}

function selectPresetAvatar(url: string): void {
  form.avatarUrl = url;
  showAvatarModal.value = false;
}

function resetDefaultAvatar(): void {
  form.avatarUrl = null;
  showAvatarModal.value = false;
}

function onBirthDateChange(e: { detail: { value: string } }): void {
  form.birthDate = e.detail.value;
}

async function saveProfile(): Promise<void> {
  const cleanNick = form.nickname.trim();
  if (!cleanNick) {
    uni.showToast({ title: "显示昵称不能为空", icon: "none" });
    return;
  }
  saving.value = true;
  try {
    await userStore.updateProfile({
      nickname: cleanNick,
      avatar_url: form.avatarUrl,
      gender: form.gender === "未设置" ? null : form.gender,
      birth_date: form.birthDate.trim() || null,
      relation_label: form.relationLabel.trim() || null,
      bio: form.bio.trim() || null,
    });
    initialSnapshot.value = buildSnapshot();
    uni.showToast({ title: "个人资料已保存并同步健康档案", icon: "success" });
  } catch {
    // handled in request wrapper
  } finally {
    saving.value = false;
  }
}

function goHealthProfiles(): void {
  uni.navigateTo({ url: "/pages/health-profiles/index" });
}

function goSecurity(): void {
  uni.navigateTo({ url: "/pages/security/index" });
}
</script>

<template>
  <view
    v-if="ready"
    class="page-shell profile-page"
    :class="{ 'is-care-mode': uiStore.careMode }"
  >
    <!-- 仅在 H5 刷新无上一页历史栈时按需显示兜底回首页 -->
    <view v-if="showHomeFallback" class="fallback-top">
      <text class="fallback-home-link" @click="goHomeFallback()">
        ⌂ 返回首页
      </text>
    </view>

    <!-- 深青个人名片头卡 -->
    <view
      class="profile-hero-card xs-fade-up"
      data-testid="profile-hero-card"
    >
      <view
        class="hero-avatar-wrap xs-pressable"
        data-testid="open-avatar-picker"
        @click="showAvatarModal = true"
      >
        <view class="hero-avatar-circle">
          <image
            v-if="form.avatarUrl"
            :src="form.avatarUrl"
            mode="aspectFill"
            class="hero-avatar-img"
          />
          <text v-else class="hero-avatar-text">{{ previewAvatarChar }}</text>
        </view>
        <view class="hero-avatar-cam">
          <text class="hero-cam-icon">📷</text>
        </view>
      </view>

      <view class="hero-profile-info">
        <view class="hero-name-row">
          <text class="hero-nick">
            {{ form.nickname.trim() || userStore.user?.nickname || "家庭成员" }}
          </text>
          <text v-if="form.relationLabel.trim()" class="hero-rel-pill">
            {{ form.relationLabel.trim() }}
          </text>
          <text class="hero-role-pill">
            {{ userStore.isAdmin ? "药箱管理员" : "家庭成员" }}
          </text>
        </view>
        <text class="hero-phone-line">
          📱
          {{
            userStore.user?.phone_bound
              ? userStore.user.phone_masked
              : "未绑定手机号"
          }}
          · {{ userStore.family?.name || "家庭药箱" }}
        </text>
        <text
          class="hero-change-avatar"
          @click="showAvatarModal = true"
        >
          点击头像更换卡通或相册头像 ›
        </text>
      </view>
    </view>

    <!-- 清爽资料编辑卡片（去胶囊化） -->
    <view class="card section-card xs-fade-up" style="animation-delay: 40ms">
      <text class="section-title">基础档案设置</text>

      <view class="field-group">
        <text class="field-label">家庭展示昵称 *（允许家庭内常用称呼）</text>
        <input
          v-model="form.nickname"
          class="form-input"
          type="text"
          maxlength="50"
          data-testid="profile-nickname-input"
          placeholder="请输入家庭内展示昵称"
        />
      </view>

      <!-- 单行弹窗选择：家庭称谓 -->
      <view
        class="picker-row-card xs-pressable"
        data-testid="open-relation-picker"
        @click="showRelationPicker = true"
      >
        <view class="picker-row-left">
          <text class="picker-row-label">家庭称谓</text>
          <text class="picker-row-val">
            {{ form.relationLabel.trim() || "点击选择或自定义称谓（如：爸爸/妈妈）" }}
          </text>
        </view>
        <text class="picker-row-arrow">选择 ›</text>
      </view>

      <!-- 4段式分段性别选择 -->
      <view class="field-group">
        <text class="field-label">性别</text>
        <view class="seg-track">
          <view
            v-for="g in GENDER_OPTIONS"
            :key="g"
            class="seg-item"
            :class="{ 'is-active': form.gender === g }"
            :data-testid="`gender-seg-${g}`"
            @click="form.gender = g"
          >
            <text class="seg-text">{{ g }}</text>
          </view>
        </view>
      </view>

      <!-- 出生日期 + 自动年龄计算 -->
      <view class="field-group">
        <view class="label-between">
          <text class="field-label" style="margin-bottom: 0">
            出生日期（用于急救卡年龄段参考）
          </text>
          <text
            v-if="form.birthDate"
            class="clear-link"
            @click="form.birthDate = ''"
          >
            清除
          </text>
        </view>
        <picker mode="date" :value="form.birthDate" @change="onBirthDateChange">
          <view class="picker-box">
            <text :class="form.birthDate ? 'picker-val' : 'picker-placeholder'">
              {{
                form.birthDate
                  ? computedAge !== null
                    ? `${form.birthDate}（${computedAge} 岁）`
                    : form.birthDate
                  : "点击选择出生日期（选填）"
              }}
            </text>
            <text class="picker-arrow">选择 ›</text>
          </view>
        </picker>
      </view>

      <!-- 健康关注备注 + 字数统计 -->
      <view class="field-group" style="margin-bottom: 0">
        <text class="field-label">个人健康关注备注 / 签名</text>
        <view class="textarea-shell">
          <textarea
            v-model="form.bio"
            class="form-textarea"
            maxlength="200"
            placeholder="如：换季注意备过敏药、负责全家药品定期清点"
          />
          <text class="bio-counter">{{ form.bio.length }}/200</text>
        </view>
      </view>
    </view>

    <!-- 快捷联动入口 -->
    <view class="card link-card xs-fade-up" style="animation-delay: 80ms">
      <view class="link-row xs-pressable" @click="goHealthProfiles">
        <view class="link-text-col">
          <text class="link-title">我的与家人健康档案</text>
          <text class="link-sub">管理过敏史、慢病与老人儿童用药档案</text>
        </view>
        <text class="link-arrow">前往 ›</text>
      </view>
      <view class="divider" />
      <view class="link-row xs-pressable" @click="goSecurity">
        <view class="link-text-col">
          <view class="link-title-row">
            <text class="link-title">手机号与邮箱绑定</text>
            <text
              class="bind-badge"
              :class="userStore.user?.phone_bound ? 'is-bound' : 'is-unbound'"
            >
              {{ userStore.user?.phone_bound ? "手机已绑定" : "未绑手机" }}
            </text>
          </view>
          <text class="link-sub">
            {{
              userStore.user?.phone_bound
                ? `手机：${userStore.user.phone_masked}`
                : "暂未绑定手机号"
            }}
            ·
            {{
              userStore.user?.email_bound
                ? `邮箱：${userStore.user.email_masked}`
                : "暂未绑定邮箱"
            }}
          </text>
        </view>
        <text class="link-arrow">管理 ›</text>
      </view>
    </view>

    <MedicalDisclaimer variant="compact" />

    <!-- 吸底固定保存栏 -->
    <view class="sticky-save-bar">
      <text class="sticky-hint" :class="{ 'is-dirty': isDirty }">
        {{
          isDirty
            ? "● 有未保存的个人资料更改"
            : "资料将自动同步至个人健康档案"
        }}
      </text>
      <button
        class="btn-primary sticky-save-btn xs-pressable"
        :disabled="saving"
        data-testid="profile-save-btn"
        @click="saveProfile"
      >
        {{ saving ? "保存中..." : "保存个人资料" }}
      </button>
    </view>

    <!-- 底部弹出更换头像面板 -->
    <view
      v-if="showAvatarModal"
      class="sheet-mask xs-mask-in"
      data-testid="avatar-picker-modal"
      @click="showAvatarModal = false"
    >
      <view class="sheet-card xs-pop-in" @click.stop>
        <view class="sheet-head">
          <view>
            <text class="sheet-title">更换个人头像</text>
            <text class="sheet-sub">选择内置卡通头像，或从相册上传照片</text>
          </view>
          <text class="sheet-close" @click="showAvatarModal = false">关闭</text>
        </view>

        <view class="preset-avatar-grid">
          <view
            v-for="item in PRESET_AVATARS"
            :key="item.url"
            class="preset-avatar-item xs-pressable"
            :class="{ 'is-selected': form.avatarUrl === item.url }"
            :data-testid="`avatar-opt-${item.label}`"
            @click="selectPresetAvatar(item.url)"
          >
            <image :src="item.url" mode="aspectFill" class="preset-avatar-img" />
            <text class="preset-avatar-label">{{ item.label }}</text>
          </view>
        </view>

        <view class="sheet-ops">
          <button
            class="btn-primary sheet-op-btn xs-pressable"
            :disabled="uploadingAvatar || saving"
            @click="handleChooseAvatar"
          >
            {{ uploadingAvatar ? "处理中..." : "从相册 / 拍照上传" }}
          </button>
          <button
            class="btn-outline sheet-op-btn xs-pressable"
            :disabled="saving || !form.avatarUrl"
            @click="resetDefaultAvatar"
          >
            恢复首字头像
          </button>
        </view>
      </view>
    </view>

    <!-- 家庭称谓选择弹窗 -->
    <OptionPickerModal
      v-model:visible="showRelationPicker"
      v-model="form.relationLabel"
      title="选择家庭称谓"
      subtitle="将在家庭成员列表、用药记录与急救卡中展示"
      layout="grid"
      :options="relationPickerOptions"
      custom-placeholder="输入自定义称谓（如：外婆、大宝）"
    />
  </view>
</template>

<style scoped>
.profile-page {
  padding-bottom: 92px;
}

.fallback-top {
  margin-bottom: 8px;
}

.fallback-home-link {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
  cursor: pointer;
}

.profile-hero-card {
  background: linear-gradient(135deg, #0A4D46 0%, #0F766E 62%, #158B80 100%);
  border-radius: 16px;
  padding: 16px 14px;
  margin-bottom: 12px;
  color: #FFFFFF;
  display: flex;
  align-items: center;
  gap: 13px;
  box-shadow: 0 8px 20px rgba(10, 77, 70, 0.2);
}

.hero-avatar-wrap {
  position: relative;
  flex-shrink: 0;
  cursor: pointer;
}

.hero-avatar-circle {
  width: 68px;
  height: 68px;
  border-radius: 50%;
  background-color: rgba(255, 255, 255, 0.2);
  border: 2px solid rgba(255, 255, 255, 0.65);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.hero-avatar-img {
  width: 100%;
  height: 100%;
  display: block;
}

.hero-avatar-text {
  color: #FFFFFF;
  font-size: 26px;
  font-weight: 800;
}

.hero-avatar-cam {
  position: absolute;
  right: -2px;
  bottom: -2px;
  width: 24px;
  height: 24px;
  border-radius: 999px;
  background-color: #FFFFFF;
  border: 1.5px solid #0F766E;
  display: flex;
  align-items: center;
  justify-content: center;
}

.hero-cam-icon {
  font-size: 11px;
  line-height: 1;
}

.hero-profile-info {
  flex: 1;
  min-width: 0;
}

.hero-name-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.hero-nick {
  font-size: 19px;
  font-weight: 800;
  color: #FFFFFF;
}

.hero-rel-pill,
.hero-role-pill {
  font-size: 10px;
  font-weight: 700;
  color: #E6FAF7;
  background-color: rgba(255, 255, 255, 0.18);
  padding: 2px 7px;
  border-radius: 999px;
}

.hero-phone-line {
  display: block;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.86);
  margin-top: 4px;
}

.hero-change-avatar {
  display: inline-block;
  font-size: 11px;
  font-weight: 600;
  color: #B7F0E6;
  margin-top: 5px;
  cursor: pointer;
}

.section-card,
.link-card {
  margin-bottom: 12px;
}

.section-title {
  display: block;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 12px;
}

.field-group {
  margin-bottom: 12px;
}

.label-between {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.field-label {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 6px;
}

.form-input {
  width: 100%;
  height: 40px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 9px;
  padding: 0 12px;
  font-size: 14px;
  color: var(--text-main);
  box-sizing: border-box;
}

.picker-row-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background-color: #F7FAF9;
  border: 1px solid #DCE7E3;
  margin-bottom: 12px;
  cursor: pointer;
}

.picker-row-left {
  flex: 1;
  min-width: 0;
}

.picker-row-label {
  display: block;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  margin-bottom: 2px;
}

.picker-row-val {
  display: block;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.picker-row-arrow {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.seg-track {
  display: flex;
  background-color: #E8F0ED;
  border-radius: 10px;
  padding: 3px;
  gap: 3px;
}

.seg-item {
  flex: 1;
  height: 34px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  cursor: pointer;
}

.seg-item.is-active {
  background-color: #FFFFFF;
  box-shadow: 0 1px 4px rgba(17, 24, 22, 0.08);
}

.seg-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.seg-item.is-active .seg-text {
  font-weight: 700;
  color: var(--color-primary-dark);
}

.clear-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  cursor: pointer;
}

.picker-box {
  height: 40px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 9px;
  padding: 0 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.picker-val {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-main);
}

.picker-placeholder {
  font-size: 13px;
  color: var(--text-muted);
}

.picker-arrow {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
}

.textarea-shell {
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 9px;
  padding: 9px 12px 6px;
}

.form-textarea {
  width: 100%;
  height: 68px;
  font-size: 13px;
  line-height: 1.5;
  color: var(--text-main);
  box-sizing: border-box;
}

.bio-counter {
  display: block;
  text-align: right;
  font-size: 10px;
  color: var(--text-muted);
  margin-top: 2px;
}

.link-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 0;
  cursor: pointer;
}

.link-text-col {
  flex: 1;
  min-width: 0;
}

.link-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.link-title {
  display: block;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.bind-badge {
  font-size: 10px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 999px;
}

.bind-badge.is-bound {
  color: #0F766E;
  background-color: #DDF3EE;
}

.bind-badge.is-unbound {
  color: #B45309;
  background-color: #FEF3C7;
}

.link-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.link-arrow {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.divider {
  height: 1px;
  background-color: #E8EFEC;
  margin: 10px 0;
}

.sticky-save-bar {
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
  justify-content: space-between;
  gap: 10px;
  box-shadow: 0 -4px 16px rgba(17, 24, 22, 0.08);
}

/* #ifdef H5 */
.sticky-save-bar {
  left: 50%;
  right: auto;
  transform: translateX(-50%);
  width: 100%;
  max-width: var(--app-max-width, 100%);
}
/* #endif */

.sticky-hint {
  flex: 1;
  min-width: 0;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sticky-hint.is-dirty {
  color: #B45309;
}

.sticky-save-btn {
  height: 40px;
  line-height: 40px;
  font-size: 14px;
  padding: 0 18px;
  flex-shrink: 0;
}

.sheet-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1200;
  background-color: rgba(17, 24, 22, 0.56);
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
}

.sheet-card {
  width: 100%;
  max-width: 540px;
  margin: 0 auto;
  background-color: #FFFFFF;
  border-radius: 18px 18px 0 0;
  padding: 16px 16px 20px;
  box-sizing: border-box;
  box-shadow: 0 -8px 28px rgba(17, 24, 22, 0.16);
}

.sheet-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.sheet-title {
  display: block;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.sheet-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.sheet-close {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  padding: 4px 8px;
  cursor: pointer;
}

.preset-avatar-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-bottom: 14px;
}

.preset-avatar-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 9px 4px;
  border-radius: 10px;
  border: 1.5px solid #E4ECE9;
  background-color: #FAFDFC;
  cursor: pointer;
}

.preset-avatar-item.is-selected {
  border-color: var(--color-primary);
  background-color: var(--color-primary-soft);
}

.preset-avatar-img {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  display: block;
}

.preset-avatar-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary);
}

.preset-avatar-item.is-selected .preset-avatar-label {
  color: var(--color-primary-dark);
}

.sheet-ops {
  display: flex;
  gap: 8px;
}

.sheet-op-btn {
  flex: 1;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
}

.is-care-mode .section-title,
.is-care-mode .hero-nick,
.is-care-mode .link-title {
  font-size: 18px;
}

.is-care-mode .field-label,
.is-care-mode .picker-row-label {
  font-size: 15px;
}

.is-care-mode .form-input,
.is-care-mode .picker-row-val,
.is-care-mode .seg-text {
  font-size: 16px;
}

.is-care-mode .sticky-save-btn {
  height: 46px;
  line-height: 46px;
  font-size: 16px;
}
</style>
