<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import {
  getSchedulerStatusApi,
  refreshExpiryStatusApi,
} from "@/api/recognize";
import type { SchedulerStatusOut } from "@/api/types";
import BottomNav from "@/components/BottomNav.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const medicineStore = useMedicineStore();

const ready = ref(false);
const editingName = ref(false);
const familyNameInput = ref("");
const inviteCodeInput = ref("");
const savingName = ref(false);
const joining = ref(false);
const schedulerStatus = ref<SchedulerStatusOut | null>(null);
const refreshingExpiry = ref(false);
const lastRefreshTip = ref("");

const avatarChar = computed(() => {
  const nick = userStore.user?.nickname || userStore.user?.username || "箱";
  return nick.slice(0, 1).toUpperCase();
});

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  ready.value = true;
  try {
    const [, , , sched] = await Promise.all([
      userStore.fetchMe(),
      userStore.fetchFamily(),
      medicineStore.fetchDashboard(),
      getSchedulerStatusApi().catch(() => null),
    ]);
    schedulerStatus.value = sched;
    familyNameInput.value = userStore.family?.name || "";
  } catch {
    // error toast handled by request wrapper
  }
});

async function handleManualRefreshExpiry(): Promise<void> {
  refreshingExpiry.value = true;
  try {
    const res = await refreshExpiryStatusApi();
    lastRefreshTip.value = `已扫描 ${res.scanned_batches} 个批次，更新 ${res.updated_batches} 个状态（${res.refreshed_at}）`;
    await Promise.all([
      medicineStore.fetchDashboard(),
      getSchedulerStatusApi()
        .then((s) => {
          schedulerStatus.value = s;
        })
        .catch(() => undefined),
    ]);
    uni.showToast({
      title: `刷新完成：扫描 ${res.scanned_batches} 批`,
      icon: "success",
    });
  } catch {
    // handled in request wrapper
  } finally {
    refreshingExpiry.value = false;
  }
}

function copyInviteCode(): void {
  const code = userStore.family?.invite_code;
  if (!code) return;
  uni.setClipboardData({
    data: code,
    success: () => {
      uni.showToast({ title: `邀请码 ${code} 已复制`, icon: "success" });
    },
    fail: () => {
      uni.showToast({ title: `家庭邀请码：${code}`, icon: "none" });
    },
  });
}

function startEditFamilyName(): void {
  familyNameInput.value = userStore.family?.name || "";
  editingName.value = true;
}

async function saveFamilyName(): Promise<void> {
  const clean = familyNameInput.value.trim();
  if (!clean) {
    uni.showToast({ title: "家庭名称不能为空", icon: "none" });
    return;
  }
  savingName.value = true;
  try {
    await userStore.updateFamilyName(clean);
    editingName.value = false;
    uni.showToast({ title: "家庭名称已更新", icon: "success" });
  } catch {
    // handled in request wrapper
  } finally {
    savingName.value = false;
  }
}

function confirmJoinFamily(): void {
  const code = inviteCodeInput.value.trim().toUpperCase();
  if (code.length !== 6) {
    uni.showToast({ title: "请输入 6 位家庭邀请码", icon: "none" });
    return;
  }
  uni.showModal({
    title: "加入其他家庭空间",
    content: `确定要通过邀请码「${code}」加入新家庭吗？切换后将展示目标家庭的共享药箱库存。`,
    success: async (res) => {
      if (!res.confirm) return;
      joining.value = true;
      try {
        await userStore.joinFamily(code);
        inviteCodeInput.value = "";
        medicineStore.clearState();
        await medicineStore.fetchDashboard();
        uni.showToast({ title: "已成功加入家庭空间", icon: "success" });
      } catch {
        // handled in request wrapper
      } finally {
        joining.value = false;
      }
    },
  });
}

function confirmLogout(): void {
  uni.showModal({
    title: "退出登录",
    content: "确定要退出当前账号并返回登录页吗？",
    success: (res) => {
      if (!res.confirm) return;
      userStore.logout();
      medicineStore.clearState();
      uni.reLaunch({ url: "/pages/login/index" });
    },
  });
}
</script>

<template>
  <view v-if="ready" class="page-shell">
    <!-- 当前用户卡片 -->
    <view class="card user-card">
      <view class="avatar-circle">
        <text class="avatar-text">{{ avatarChar }}</text>
      </view>
      <view class="user-info">
        <view class="user-top">
          <text class="user-nickname">{{ userStore.user?.nickname }}</text>
          <text class="role-pill" :class="{ 'is-admin': userStore.isAdmin }">
            {{ userStore.isAdmin ? "家庭管理员" : "家庭成员" }}
          </text>
        </view>
        <text class="user-username">@{{ userStore.user?.username }}</text>
      </view>
    </view>

    <!-- 家庭空间与邀请码 -->
    <view v-if="userStore.family" class="card family-card">
      <view class="family-header">
        <view v-if="!editingName" class="family-title-row">
          <text class="family-title">{{ userStore.family.name }}</text>
          <text
            v-if="userStore.isAdmin"
            class="edit-link"
            @click="startEditFamilyName"
          >
            修改名称
          </text>
        </view>

        <view v-else class="edit-name-row">
          <input
            v-model="familyNameInput"
            class="name-input"
            type="text"
            placeholder="输入新家庭名称"
          />
          <button
            class="btn-primary save-mini-btn"
            :disabled="savingName"
            @click="saveFamilyName"
          >
            保存
          </button>
          <button
            class="btn-outline save-mini-btn"
            @click="editingName = false"
          >
            取消
          </button>
        </view>
      </view>

      <view class="invite-box">
        <view class="invite-left">
          <text class="invite-label">6 位家庭共享邀请码</text>
          <text class="invite-code">{{ userStore.family.invite_code }}</text>
        </view>
        <button class="btn-outline copy-btn" @click="copyInviteCode">
          复制邀请码
        </button>
      </view>
      <text class="invite-tip">
        将邀请码分享给家人，对方登录后输入即可共同管理同一家庭药箱库存。
      </text>
    </view>

    <!-- 家庭成员列表 -->
    <view v-if="userStore.family" class="card members-card">
      <view class="section-top">
        <text class="section-title">家庭成员</text>
        <text class="section-count">
          {{ userStore.family.members.length }} 人
        </text>
      </view>

      <view class="member-list">
        <view
          v-for="member in userStore.family.members"
          :key="member.id"
          class="member-row"
        >
          <view class="member-left">
            <text class="member-name">{{ member.nickname }}</text>
            <text class="member-username">@{{ member.username }}</text>
          </view>
          <text
            class="role-pill"
            :class="{ 'is-admin': member.role === 'admin' }"
          >
            {{ member.role === "admin" ? "管理员" : "成员" }}
          </text>
        </view>
      </view>
    </view>

    <!-- 加入其他家庭 -->
    <view class="card join-card">
      <text class="section-title">加入其他家庭</text>
      <text class="join-desc">
        输入家人提供的 6 位邀请码，加入对方共享药箱：
      </text>
      <view class="join-row">
        <input
          v-model="inviteCodeInput"
          class="join-input"
          type="text"
          maxlength="6"
          placeholder="输入 6 位邀请码（如 XS2026）"
        />
        <button
          class="btn-primary join-btn"
          :disabled="joining"
          @click="confirmJoinFamily"
        >
          {{ joining ? "加入中..." : "加入家庭" }}
        </button>
      </view>
    </view>

    <!-- 效期定时预警引擎 -->
    <view class="card scheduler-card">
      <view class="section-top">
        <text class="section-title">效期定时预警引擎</text>
        <text
          class="sched-pill"
          :class="{ 'is-running': schedulerStatus?.running }"
        >
          {{ schedulerStatus?.running ? "定时运行中" : "后台待命" }}
        </text>
      </view>
      <text class="sched-desc">
        调度周期：{{ schedulerStatus?.schedule || "每日 00:05" }} 自动全库扫描并同步批次预警等级
      </text>
      <text v-if="lastRefreshTip" class="sched-tip">{{ lastRefreshTip }}</text>
      <button
        class="btn-outline sched-btn"
        :disabled="refreshingExpiry"
        @click="handleManualRefreshExpiry"
      >
        {{ refreshingExpiry ? "扫描中..." : "立即扫描刷新全库效期" }}
      </button>
    </view>

    <!-- 退出登录 -->
    <button class="btn-danger-outline logout-btn" @click="confirmLogout">
      退出登录
    </button>

    <BottomNav
      active="family"
      :restock-count="medicineStore.dashboard?.low_stock_count ?? 0"
    />
  </view>
</template>

<style scoped>
.user-card {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.avatar-circle {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background-color: var(--color-primary);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.avatar-text {
  color: #FFFFFF;
  font-size: 20px;
  font-weight: 700;
}

.user-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.user-top {
  display: flex;
  align-items: center;
  gap: 8px;
}

.user-nickname {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main);
}

.user-username {
  font-size: 12px;
  color: var(--text-muted);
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

.family-card,
.members-card,
.join-card {
  margin-bottom: 12px;
}

.family-header {
  margin-bottom: 12px;
}

.family-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.family-title {
  font-size: 17px;
  font-weight: 700;
  color: var(--text-main);
}

.edit-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  cursor: pointer;
}

.edit-name-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.name-input {
  flex: 1;
  height: 36px;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 10px;
  font-size: 14px;
  background-color: #F9FBFA;
}

.save-mini-btn {
  height: 36px;
  line-height: 34px;
  font-size: 12px;
  padding: 0 12px;
}

.invite-box {
  background-color: #F4F9F8;
  border: 1px solid #C2DED9;
  border-radius: 10px;
  padding: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}

.invite-left {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.invite-label {
  font-size: 11px;
  color: var(--text-secondary);
}

.invite-code {
  font-size: 22px;
  font-weight: 700;
  letter-spacing: 3px;
  color: var(--color-primary-dark);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.copy-btn {
  height: 36px;
  line-height: 34px;
  font-size: 12px;
  padding: 0 12px;
  flex-shrink: 0;
}

.invite-tip {
  font-size: 12px;
  color: var(--text-muted);
}

.section-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.section-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.section-count {
  font-size: 12px;
  color: var(--text-muted);
}

.member-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.member-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  border-radius: 8px;
  background-color: #F8FAF9;
}

.member-left {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.member-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-main);
}

.member-username {
  font-size: 12px;
  color: var(--text-muted);
}

.join-desc {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin: 4px 0 10px;
}

.join-row {
  display: flex;
  gap: 8px;
}

.join-input {
  flex: 1;
  height: 40px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 9px;
  padding: 0 12px;
  font-size: 14px;
  text-transform: uppercase;
}

.join-btn {
  height: 40px;
  line-height: 40px;
  font-size: 13px;
  padding: 0 14px;
  flex-shrink: 0;
}

.logout-btn {
  width: 100%;
  height: 42px;
  line-height: 40px;
  font-size: 14px;
  margin-top: 4px;
}

.scheduler-card {
  margin-bottom: 12px;
}

.sched-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background-color: #EEF3F1;
  color: var(--text-secondary);
}

.sched-pill.is-running {
  background-color: var(--status-safe-bg);
  color: var(--status-safe);
}

.sched-desc {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 8px;
}

.sched-tip {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 6px 10px;
  border-radius: 8px;
  margin-bottom: 8px;
}

.sched-btn {
  width: 100%;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
}
</style>
