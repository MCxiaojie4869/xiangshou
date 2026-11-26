<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import type { FamilyMemberOut } from "@/api/types";
import BottomNav from "@/components/BottomNav.vue";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const medicineStore = useMedicineStore();
const uiStore = useUiStore();

const ready = ref(false);

const avatarChar = computed(() => {
  const nick = userStore.user?.nickname || userStore.user?.username || "箱";
  return nick.slice(0, 1).toUpperCase();
});

function memberAvatarChar(member: FamilyMemberOut): string {
  const nick = member.nickname || member.username || "箱";
  return nick.slice(0, 1).toUpperCase();
}

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  ready.value = true;
  try {
    await Promise.all([
      userStore.fetchMe(),
      userStore.fetchFamily(),
      medicineStore.fetchDashboard(),
    ]);
  } catch {
    // error toast handled by request wrapper
  }
});

function navigateTo(url: string): void {
  uni.navigateTo({ url });
}

function handleToggleCareMode(): void {
  uiStore.toggleCareMode();
  uni.showToast({
    title: uiStore.careMode ? "已开启长辈关怀大字版" : "已切回标准清晰版",
    icon: "none",
  });
}

function confirmLogout(): void {
  uni.showModal({
    title: "退出登录",
    content: "确定要安全退出当前账号并销毁服务端登录凭证吗？",
    success: async (res) => {
      if (!res.confirm) return;
      await userStore.logout();
      medicineStore.clearState();
      uni.reLaunch({ url: "/pages/login/index" });
    },
  });
}
</script>

<template>
  <view
    v-if="ready"
    class="page-shell"
    :class="{ 'is-care-mode': uiStore.careMode }"
  >
    <!-- 个人中心卡片 -->
    <view
      class="card user-card xs-fade-up xs-pressable"
      @click="navigateTo('/pages/profile/index')"
    >
      <view class="user-header-row">
        <view class="avatar-wrap">
          <view class="avatar-circle">
            <image
              v-if="userStore.user?.avatar_url"
              :src="userStore.user.avatar_url"
              mode="aspectFill"
              class="avatar-img"
            />
            <text v-else class="avatar-text">{{ avatarChar }}</text>
          </view>
          <view class="avatar-edit-badge">
            <image
              src="/static/icons/act-camera.png"
              mode="aspectFit"
              class="avatar-edit-icon"
            />
          </view>
        </view>
        <view class="user-info">
          <view class="user-top">
            <text class="user-nickname">{{ userStore.user?.nickname }}</text>
            <text
              v-if="userStore.user?.relation_label"
              class="relation-pill"
            >
              {{ userStore.user.relation_label }}
            </text>
            <text class="role-pill" :class="{ 'is-admin': userStore.isAdmin }">
              {{ userStore.isAdmin ? "家庭管理员" : "家庭成员" }}
            </text>
          </view>
          <text class="user-username">
            @{{ userStore.user?.username }}
            <text v-if="userStore.user?.phone_bound">
              · {{ userStore.user.phone_masked }}
            </text>
          </text>
          <text v-if="userStore.user?.bio" class="user-bio">
            {{ userStore.user.bio }}
          </text>
        </view>
        <text class="profile-enter-arrow">资料 ›</text>
      </view>
    </view>

    <!-- 长辈关怀大字版切换卡 -->
    <view
      class="card care-toggle-card xs-fade-up xs-pressable"
      style="animation-delay: 30ms"
      @click="handleToggleCareMode"
    >
      <view class="care-left">
        <view class="care-title-row">
          <text class="care-badge">适老关怀</text>
          <text class="care-title">长辈关怀大字版</text>
        </view>
        <text class="care-desc">
          大字号 · 大按钮 · 首页精简为拍照、问药、打卡三大入口
        </text>
      </view>
      <text class="care-switch-pill" :class="{ 'is-on': uiStore.careMode }">
        {{ uiStore.careMode ? "已开启" : "标准版" }}
      </text>
    </view>

    <!-- 当前家庭空间概览卡（家庭码/切换/成员管理全部收口至独立二级页） -->
    <view
      v-if="userStore.family"
      class="card space-overview-card xs-fade-up xs-pressable"
      style="animation-delay: 50ms"
      @click="navigateTo('/pages/family-space/index')"
    >
      <view class="space-head">
        <view class="space-title-wrap">
          <text class="space-name">{{ userStore.family.name }}</text>
          <text class="space-count-pill">
            {{ userStore.family.members.length }} 位成员
          </text>
        </view>
        <text class="space-enter-btn">家庭码 / 切换家庭 ›</text>
      </view>

      <view class="member-strip">
        <view
          v-for="member in userStore.family.members.slice(0, 5)"
          :key="member.id"
          class="strip-member"
        >
          <view class="strip-avatar">
            <image
              v-if="member.avatar_url"
              :src="member.avatar_url"
              mode="aspectFill"
              class="strip-avatar-img"
            />
            <text v-else class="strip-avatar-text">{{ memberAvatarChar(member) }}</text>
          </view>
          <text class="strip-nick">{{ member.nickname }}</text>
        </view>
      </view>

      <text class="space-hint">
        查看/复制 6 位邀请码、加入或切换家庭空间与管理成员权限
      </text>
    </view>

    <!-- 2x3 功能导航区 -->
    <view class="hub-grid xs-fade-up" style="animation-delay: 80ms">
      <view
        class="card hub-tile xs-pressable"
        @click="navigateTo('/pages/emergency-card/index')"
      >
        <text class="hub-title">就医急救卡</text>
        <text class="hub-sub">过敏史 · 7天服药速览</text>
      </view>
      <view
        class="card hub-tile xs-pressable"
        @click="navigateTo('/pages/analytics/index')"
      >
        <text class="hub-title">药箱健康报表</text>
        <text class="hub-sub">90天效期轴 · 依从率</text>
      </view>
      <view
        class="card hub-tile xs-pressable"
        @click="navigateTo('/pages/profile/index')"
      >
        <text class="hub-title">个人资料</text>
        <text class="hub-sub">头像 · 称谓 · 简介</text>
      </view>
      <view
        class="card hub-tile xs-pressable"
        @click="navigateTo('/pages/health-profiles/index')"
      >
        <text class="hub-title">健康档案</text>
        <text class="hub-sub">过敏史 · 老人儿童代管</text>
      </view>
      <view
        class="card hub-tile xs-pressable"
        @click="navigateTo('/pages/security/index')"
      >
        <text class="hub-title">账号与安全</text>
        <text class="hub-sub">绑定手机 · 登录记录</text>
      </view>
      <view
        class="card hub-tile xs-pressable"
        @click="navigateTo('/pages/settings/index')"
      >
        <text class="hub-title">系统设置</text>
        <text class="hub-sub">效期引擎 · 免责声明</text>
      </view>
    </view>

    <!-- 退出登录 -->
    <button class="btn-danger-outline logout-btn xs-pressable" @click="confirmLogout">
      退出登录
    </button>

    <MedicalDisclaimer variant="compact" />

    <BottomNav
      active="family"
      :restock-count="medicineStore.dashboard?.low_stock_count ?? 0"
    />
  </view>
</template>

<style scoped>
.user-card {
  margin-bottom: 10px;
  cursor: pointer;
}

.user-header-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.avatar-wrap {
  position: relative;
  width: 52px;
  height: 52px;
  flex-shrink: 0;
}

.avatar-circle {
  width: 52px;
  height: 52px;
  border-radius: 50%;
  background-color: var(--color-primary);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  border: 2px solid #D5EBE7;
}

.avatar-img {
  width: 100%;
  height: 100%;
  display: block;
  border-radius: 50%;
}

.avatar-edit-badge {
  position: absolute;
  right: -2px;
  bottom: -2px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background-color: #FFFFFF;
  border: 1.5px solid #D5E3DF;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 2px 6px rgba(17, 24, 22, 0.14);
}

.avatar-edit-icon {
  width: 11px;
  height: 11px;
  display: block;
}

.avatar-text {
  color: #FFFFFF;
  font-size: 20px;
  font-weight: 700;
}

.user-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.user-top {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.user-nickname {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.relation-pill {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
  background-color: #F4F7F6;
  color: var(--text-secondary);
}

.user-username {
  font-size: 12px;
  color: var(--text-muted);
}

.user-bio {
  font-size: 12px;
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.profile-enter-arrow {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  flex-shrink: 0;
}

.role-pill {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  background-color: #EEF3F1;
  color: var(--text-secondary);
}

.role-pill.is-admin {
  background-color: var(--color-primary-soft);
  color: var(--color-primary-dark);
}

.care-toggle-card {
  margin-bottom: 10px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  border: 1px solid #C6E2DA;
  background: linear-gradient(135deg, #F3FAF8 0%, #FFFFFF 100%);
  cursor: pointer;
}

.care-left {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.care-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.care-badge {
  font-size: 10px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 2px 6px;
  border-radius: 999px;
}

.care-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.care-desc {
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.4;
}

.care-switch-pill {
  font-size: 12px;
  font-weight: 700;
  padding: 6px 12px;
  border-radius: 999px;
  background-color: #EEF3F1;
  color: var(--text-secondary);
  flex-shrink: 0;
}

.care-switch-pill.is-on {
  background-color: var(--color-primary);
  color: #FFFFFF;
}

.space-overview-card {
  margin-bottom: 10px;
  cursor: pointer;
}

.space-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.space-title-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  flex: 1;
}

.space-name {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.space-count-pill {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 2px 7px;
  border-radius: 999px;
  flex-shrink: 0;
}

.space-enter-btn {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.member-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 8px;
}

.strip-member {
  display: flex;
  align-items: center;
  gap: 5px;
  background-color: #F6F9F8;
  border: 1px solid #E2ECE8;
  border-radius: 999px;
  padding: 3px 9px 3px 4px;
}

.strip-avatar {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background-color: var(--color-primary);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  flex-shrink: 0;
}

.strip-avatar-img {
  width: 100%;
  height: 100%;
  display: block;
  border-radius: 50%;
}

.strip-avatar-text {
  font-size: 10px;
  font-weight: 700;
  color: #FFFFFF;
}

.strip-nick {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-main);
}

.space-hint {
  display: block;
  font-size: 11px;
  color: var(--text-muted);
}

.hub-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
  margin-bottom: 12px;
}

.hub-tile {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  cursor: pointer;
}

.hub-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.hub-sub {
  font-size: 11px;
  color: var(--text-muted);
}

.logout-btn {
  width: 100%;
  height: 42px;
  line-height: 40px;
  font-size: 14px;
  margin-top: 4px;
}

.is-care-mode .user-nickname {
  font-size: 19px;
}

.is-care-mode .care-title,
.is-care-mode .space-name,
.is-care-mode .hub-title {
  font-size: 17px;
}

.is-care-mode .care-desc,
.is-care-mode .space-hint,
.is-care-mode .hub-sub {
  font-size: 13px;
}

.is-care-mode .logout-btn {
  height: 48px;
  line-height: 46px;
  font-size: 16px;
}
</style>
