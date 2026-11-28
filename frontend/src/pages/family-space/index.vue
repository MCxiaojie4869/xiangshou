<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import type { FamilyMemberOut } from "@/api/types";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import { goHomeFallback, shouldShowHomeFallback } from "@/utils/nav";

const userStore = useUserStore();
const medicineStore = useMedicineStore();
const uiStore = useUiStore();

const ready = ref(false);
const showHomeFallback = ref(false);
const editingName = ref(false);
const familyNameInput = ref("");
const inviteCodeInput = ref("");
const savingName = ref(false);
const joining = ref(false);
const leaving = ref(false);
const resettingCode = ref(false);

const canLeaveFamily = computed(
  () => (userStore.family?.members?.length ?? 0) > 1,
);

function memberAvatarChar(member: FamilyMemberOut): string {
  const nick = member.nickname || member.username || "箱";
  return nick.slice(0, 1).toUpperCase();
}

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  showHomeFallback.value = shouldShowHomeFallback();
  ready.value = true;
  try {
    await Promise.all([userStore.fetchMe(), userStore.fetchFamily()]);
    familyNameInput.value = userStore.family?.name || "";
  } catch {
    // error toast handled by request wrapper
  }
});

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

function confirmResetInviteCode(): void {
  uni.showModal({
    title: "重置家庭邀请码",
    content: "重置后原邀请码将立即失效，已加入的家庭成员不受影响。是否继续？",
    success: async (res) => {
      if (!res.confirm) return;
      resettingCode.value = true;
      try {
        await userStore.resetInviteCode();
        uni.showToast({ title: "邀请码已重置", icon: "success" });
      } catch {
        // handled in request wrapper
      } finally {
        resettingCode.value = false;
      }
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

function confirmLeaveFamily(): void {
  const famName = userStore.family?.name || "当前家庭";
  uni.showModal({
    title: "退出当前家庭",
    content: `退出「${famName}」后，系统将为您创建一个全新的个人独立家庭药箱，原家庭药品将继续保留给其他成员。确定退出吗？`,
    confirmColor: "#A61B1B",
    success: async (res) => {
      if (!res.confirm) return;
      leaving.value = true;
      try {
        await userStore.leaveFamily();
        medicineStore.clearState();
        await medicineStore.fetchDashboard();
        uni.showToast({
          title: "已退出原家庭并创建独立药箱",
          icon: "success",
        });
      } catch {
        // handled in request wrapper
      } finally {
        leaving.value = false;
      }
    },
  });
}

function confirmTransferAdmin(member: FamilyMemberOut): void {
  uni.showModal({
    title: "转交家庭管理权限",
    content: `确定将管理员权限转交给「${member.nickname}」吗？转交后您的角色将变为普通成员。`,
    success: async (res) => {
      if (!res.confirm) return;
      try {
        await userStore.transferAdmin(member.id);
        uni.showToast({
          title: `已将管理员转交给 ${member.nickname}`,
          icon: "success",
        });
      } catch {
        // handled in request wrapper
      }
    },
  });
}

function confirmRemoveMember(member: FamilyMemberOut): void {
  uni.showModal({
    title: "移出家庭成员",
    content: `确定将「${member.nickname}」移出当前家庭吗？对方将被分配到独立的个人药箱空间。`,
    confirmColor: "#A61B1B",
    success: async (res) => {
      if (!res.confirm) return;
      try {
        await userStore.removeMember(member.id);
        uni.showToast({
          title: `已移出 ${member.nickname}`,
          icon: "success",
        });
      } catch {
        // handled in request wrapper
      }
    },
  });
}

function confirmJoinFamily(): void {
  const code = inviteCodeInput.value.trim().toUpperCase();
  if (code.length !== 6) {
    uni.showToast({ title: "请输入 6 位家庭邀请码", icon: "none" });
    return;
  }
  uni.showModal({
    title: "加入 / 更换家庭空间",
    content: `确定要通过邀请码「${code}」加入目标家庭吗？切换后将展示目标家庭的共享药箱库存，后续您也可随时退出或再次更换。`,
    success: async (res) => {
      if (!res.confirm) return;
      joining.value = true;
      try {
        await userStore.joinFamily(code);
        inviteCodeInput.value = "";
        medicineStore.clearState();
        await medicineStore.fetchDashboard();
        uni.showToast({ title: "已成功切换家庭空间", icon: "success" });
      } catch {
        // handled in request wrapper
      } finally {
        joining.value = false;
      }
    },
  });
}
</script>

<template>
  <view
    v-if="ready"
    class="page-shell space-page"
    :class="{ 'is-care-mode': uiStore.careMode }"
  >
    <view v-if="showHomeFallback" class="nav-back-row">
      <text
        class="nav-back-text"
        @click="goHomeFallback('/pages/family/index')"
      >
        ⌂ 返回我的与家庭
      </text>
      <text class="nav-sub-tag">家庭空间管理</text>
    </view>

    <!-- Card 1: 当前家庭与 6 位共享邀请码 -->
    <view v-if="userStore.family" class="card family-card xs-fade-up">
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
        <view class="invite-btn-col">
          <button class="btn-outline copy-btn xs-pressable" @click="copyInviteCode">
            复制邀请码
          </button>
          <text
            v-if="userStore.isAdmin"
            class="reset-code-link"
            @click="confirmResetInviteCode"
          >
            {{ resettingCode ? "重置中..." : "重置邀请码" }}
          </text>
        </view>
      </view>
      <text class="invite-tip">
        将邀请码分享给家人，对方登录后输入即可共同管理同一家庭药箱库存。
      </text>

      <button
        v-if="canLeaveFamily"
        class="btn-danger-outline leave-family-btn xs-pressable"
        :disabled="leaving"
        @click="confirmLeaveFamily"
      >
        {{ leaving ? "正在退出..." : "退出当前家庭（创建个人药箱）" }}
      </button>
    </view>

    <!-- Card 2: 加入 / 切换其他家庭 -->
    <view class="card join-card xs-fade-up" style="animation-delay: 50ms">
      <text class="section-title">加入 / 切换其他家庭</text>
      <text class="join-desc">
        输入家人提供的 6 位邀请码，即可加入或切换至目标共享药箱（您的个人健康档案将自动随同迁移）：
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
          class="btn-primary join-btn xs-pressable"
          :disabled="joining"
          @click="confirmJoinFamily"
        >
          {{ joining ? "切换中..." : "加入/切换" }}
        </button>
      </view>
    </view>

    <!-- Card 3: 家庭账号成员管理 -->
    <view
      v-if="userStore.family"
      class="card members-card xs-fade-up"
      style="animation-delay: 100ms"
    >
      <view class="section-top">
        <text class="section-title">家庭账号成员</text>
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
            <view class="member-avatar">
              <image
                v-if="member.avatar_url"
                :src="member.avatar_url"
                mode="aspectFill"
                class="member-avatar-img"
              />
              <text v-else class="member-avatar-text">{{ memberAvatarChar(member) }}</text>
            </view>
            <view class="member-name-wrap">
              <text class="member-name">{{ member.nickname }}</text>
              <text class="member-username">@{{ member.username }}</text>
              <text
                v-if="member.id === userStore.user?.id"
                class="self-tag"
              >
                我
              </text>
            </view>
          </view>

          <view class="member-right">
            <text
              class="role-pill"
              :class="{ 'is-admin': member.role === 'admin' }"
            >
              {{ member.role === "admin" ? "管理员" : "成员" }}
            </text>
            <template
              v-if="userStore.isAdmin && member.id !== userStore.user?.id"
            >
              <text
                class="member-op-link"
                @click="confirmTransferAdmin(member)"
              >
                转交管理
              </text>
              <text
                class="member-op-link op-danger"
                @click="confirmRemoveMember(member)"
              >
                移出
              </text>
            </template>
          </view>
        </view>
      </view>
    </view>

    <MedicalDisclaimer variant="compact" />
  </view>
</template>

<style scoped>
.space-page {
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

.nav-sub-tag {
  font-size: 12px;
  color: var(--text-muted);
}

.family-card,
.join-card,
.members-card {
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

.invite-btn-col {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
  flex-shrink: 0;
}

.copy-btn {
  height: 34px;
  line-height: 32px;
  font-size: 12px;
  padding: 0 12px;
}

.reset-code-link {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary);
  text-decoration: underline;
  cursor: pointer;
}

.invite-tip {
  display: block;
  font-size: 12px;
  color: var(--text-muted);
}

.leave-family-btn {
  width: 100%;
  margin-top: 10px;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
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
  gap: 8px;
  padding: 9px 10px;
  border-radius: 8px;
  background-color: #F8FAF9;
  flex-wrap: wrap;
}

.member-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex: 1;
}

.member-avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background-color: var(--color-primary-soft);
  border: 1px solid #C6E2DD;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  flex-shrink: 0;
}

.member-avatar-img {
  width: 100%;
  height: 100%;
  display: block;
  border-radius: 50%;
}

.member-avatar-text {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.member-name-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  min-width: 0;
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

.self-tag {
  font-size: 10px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: #E3EFEF;
  padding: 1px 6px;
  border-radius: 6px;
}

.member-right {
  display: flex;
  align-items: center;
  gap: 8px;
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

.member-op-link {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-primary-dark);
  padding: 2px 6px;
  border-radius: 6px;
  background-color: #EEF5F3;
  cursor: pointer;
}

.op-danger {
  color: var(--status-urgent);
  background-color: #FDF2F2;
}

.is-care-mode .family-title,
.is-care-mode .section-title {
  font-size: 18px;
}

.is-care-mode .invite-code {
  font-size: 26px;
}

.is-care-mode .invite-tip,
.is-care-mode .join-desc,
.is-care-mode .member-name {
  font-size: 15px;
}

.is-care-mode .copy-btn,
.is-care-mode .join-btn {
  height: 44px;
  line-height: 42px;
  font-size: 15px;
}
</style>
