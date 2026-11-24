<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useUserStore } from "@/stores/user";
import { compressImageToBase64 } from "@/utils/image";

const userStore = useUserStore();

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
const uploadingAvatar = ref(false);
const saving = ref(false);

const form = reactive({
  nickname: "",
  avatarUrl: null as string | null,
  relationLabel: "",
  gender: "未设置",
  birthDate: "",
  bio: "",
});

const previewAvatarChar = computed(() => {
  const nick =
    form.nickname.trim() ||
    userStore.user?.nickname ||
    userStore.user?.username ||
    "箱";
  return nick.slice(0, 1).toUpperCase();
});

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  ready.value = true;
  try {
    const me = await userStore.fetchMe();
    form.nickname = me.nickname || "";
    form.avatarUrl = me.avatar_url || null;
    form.relationLabel = me.relation_label || "";
    form.gender = me.gender || "未设置";
    form.birthDate = me.birth_date || "";
    form.bio = me.bio || "";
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
    uni.showToast({ title: "个人资料已保存并同步健康档案", icon: "success" });
  } catch {
    // handled in request wrapper
  } finally {
    saving.value = false;
  }
}

function goBackHub(): void {
  uni.navigateBack({
    fail: () => {
      uni.reLaunch({ url: "/pages/family/index" });
    },
  });
}

function goHealthProfiles(): void {
  uni.navigateTo({ url: "/pages/health-profiles/index" });
}

function goSecurity(): void {
  uni.navigateTo({ url: "/pages/security/index" });
}
</script>

<template>
  <view v-if="ready" class="page-shell profile-page">
    <view class="nav-back-row" @click="goBackHub">
      <text class="nav-back-text">‹ 返回我的与家庭</text>
      <text class="nav-id-text">账号 @{{ userStore.user?.username }}</text>
    </view>

    <!-- 头像与基础信息 -->
    <view class="card section-card xs-fade-up">
      <view class="avatar-editor-box">
        <view class="avatar-preview-circle">
          <image
            v-if="form.avatarUrl"
            :src="form.avatarUrl"
            mode="aspectFill"
            class="avatar-preview-img"
          />
          <text v-else class="avatar-preview-text">{{ previewAvatarChar }}</text>
        </view>
        <view class="avatar-btn-row">
          <button
            class="btn-outline avatar-op-btn xs-pressable"
            :disabled="uploadingAvatar || saving"
            @click="handleChooseAvatar"
          >
            {{ uploadingAvatar ? "处理中..." : "上传相册/拍照" }}
          </button>
          <button
            class="btn-outline avatar-op-btn xs-pressable"
            :disabled="saving || !form.avatarUrl"
            @click="form.avatarUrl = null"
          >
            恢复默认头像
          </button>
        </view>
      </view>

      <view class="field-group">
        <text class="field-label">快捷内置头像</text>
        <view class="preset-avatar-grid">
          <view
            v-for="item in PRESET_AVATARS"
            :key="item.url"
            class="preset-avatar-item xs-pressable"
            :class="{ 'is-selected': form.avatarUrl === item.url }"
            @click="form.avatarUrl = item.url"
          >
            <image :src="item.url" mode="aspectFill" class="preset-avatar-img" />
            <text class="preset-avatar-label">{{ item.label }}</text>
          </view>
        </view>
      </view>

      <view class="field-group">
        <text class="field-label">显示昵称 *</text>
        <input
          v-model="form.nickname"
          class="form-input"
          type="text"
          maxlength="50"
          placeholder="请输入家庭内展示昵称"
        />
      </view>

      <view class="field-group">
        <text class="field-label">家庭称谓</text>
        <input
          v-model="form.relationLabel"
          class="form-input"
          type="text"
          maxlength="30"
          placeholder="如：本人、爸爸、妈妈、家庭管家"
        />
        <view class="chip-wrap">
          <text
            v-for="rel in RELATION_PRESETS"
            :key="rel"
            class="choice-chip xs-pressable"
            :class="{ 'is-active': form.relationLabel === rel }"
            @click="form.relationLabel = rel"
          >
            {{ rel }}
          </text>
        </view>
      </view>

      <view class="field-group">
        <text class="field-label">性别</text>
        <view class="chip-wrap">
          <text
            v-for="g in GENDER_OPTIONS"
            :key="g"
            class="choice-chip xs-pressable"
            :class="{ 'is-active': form.gender === g }"
            @click="form.gender = g"
          >
            {{ g }}
          </text>
        </view>
      </view>

      <view class="field-group">
        <view class="label-between">
          <text class="field-label" style="margin-bottom: 0">出生日期（用于年龄段参考）</text>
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
              {{ form.birthDate || "点击选择出生日期（选填）" }}
            </text>
            <text class="picker-arrow">▾</text>
          </view>
        </picker>
      </view>

      <view class="field-group" style="margin-bottom: 4px">
        <text class="field-label">个人健康关注备注 / 签名</text>
        <textarea
          v-model="form.bio"
          class="form-textarea"
          maxlength="200"
          placeholder="如：换季注意备过敏药、负责全家药品定期清点"
        />
      </view>

      <button
        class="btn-primary save-btn xs-pressable"
        :disabled="saving"
        @click="saveProfile"
      >
        {{ saving ? "保存中..." : "保存个人资料" }}
      </button>
    </view>

    <!-- 快捷联动入口 -->
    <view class="card link-card xs-fade-up" style="animation-delay: 60ms">
      <view class="link-row xs-pressable" @click="goHealthProfiles">
        <view>
          <text class="link-title">我的与家人健康档案</text>
          <text class="link-sub">管理过敏史、慢病与老人儿童用药档案</text>
        </view>
        <text class="link-arrow">前往 ›</text>
      </view>
      <view class="divider" />
      <view class="link-row xs-pressable" @click="goSecurity">
        <view>
          <text class="link-title">手机号与邮箱绑定（账号安全）</text>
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
  </view>
</template>

<style scoped>
.profile-page {
  padding-bottom: 32px;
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

.nav-id-text {
  font-size: 12px;
  color: var(--text-muted);
}

.section-card,
.link-card {
  margin-bottom: 12px;
}

.avatar-editor-box {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 12px;
  border-radius: 12px;
  background-color: #F6F9F8;
  border: 1px solid #E2ECE9;
  margin-bottom: 14px;
}

.avatar-preview-circle {
  width: 72px;
  height: 72px;
  border-radius: 50%;
  background-color: var(--color-primary);
  border: 2.5px solid #FFFFFF;
  box-shadow: 0 4px 12px rgba(13, 122, 111, 0.18);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.avatar-preview-img {
  width: 100%;
  height: 100%;
  display: block;
  border-radius: 50%;
}

.avatar-preview-text {
  color: #FFFFFF;
  font-size: 28px;
  font-weight: 700;
}

.avatar-btn-row {
  display: flex;
  gap: 8px;
  width: 100%;
}

.avatar-op-btn {
  flex: 1;
  height: 34px;
  line-height: 32px;
  font-size: 12px;
  padding: 0 8px;
}

.avatar-op-btn[disabled] {
  opacity: 0.45;
}

.preset-avatar-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.preset-avatar-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 8px 4px;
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
  width: 42px;
  height: 42px;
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

.field-group {
  margin-bottom: 14px;
}

.label-between {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.field-label {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 6px;
}

.clear-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-urgent);
  cursor: pointer;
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
}

.chip-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 8px;
}

.choice-chip {
  font-size: 12px;
  font-weight: 600;
  padding: 4px 11px;
  border-radius: 999px;
  background-color: #F3F7F5;
  border: 1px solid #D9E4E0;
  color: var(--text-secondary);
  cursor: pointer;
}

.choice-chip.is-active {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
  color: #FFFFFF;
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
  color: var(--text-main);
}

.picker-placeholder {
  font-size: 13px;
  color: var(--text-muted);
}

.picker-arrow {
  font-size: 12px;
  color: var(--text-muted);
}

.form-textarea {
  width: 100%;
  height: 76px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 9px;
  padding: 8px 12px;
  font-size: 13px;
  color: var(--text-main);
}

.save-btn {
  width: 100%;
  margin-top: 12px;
}

.link-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 0;
  cursor: pointer;
}

.link-title {
  display: block;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.link-sub {
  display: block;
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 2px;
}

.link-arrow {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-primary);
  flex-shrink: 0;
}

.divider {
  height: 1px;
  background-color: #EDF3F0;
  margin: 8px 0;
}
</style>
