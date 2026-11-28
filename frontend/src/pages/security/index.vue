<script setup lang="ts">
import { reactive, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import type { LoginLogOut } from "@/api/types";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUserStore } from "@/stores/user";
import { formatDateTime } from "@/utils/format";
import { goHomeFallback, shouldShowHomeFallback } from "@/utils/nav";

const userStore = useUserStore();
const medicineStore = useMedicineStore();

const ready = ref(false);
const showHomeFallback = ref(false);
const loadingLogs = ref(false);
const loginLogs = ref<LoginLogOut[]>([]);

// Bind contact modal
const showBindModal = ref(false);
const bindType = ref<"phone" | "email">("phone");
const bindTarget = ref("");
const bindCode = ref("");
const sendingBindCode = ref(false);
const bindDevCode = ref("");
const savingBind = ref(false);

// Change password modal
const showPasswordModal = ref(false);
const passwordForm = reactive({
  oldPassword: "",
  newPassword: "",
  confirmPassword: "",
});
const savingPassword = ref(false);

// Deactivate modal
const showDeactivateModal = ref(false);
const deactivatePassword = ref("");
const deactivating = ref(false);

const METHOD_LABEL: Record<string, string> = {
  password: "密码登录",
  code: "验证码登录",
  register: "新用户注册",
};

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  showHomeFallback.value = shouldShowHomeFallback();
  ready.value = true;
  loadingLogs.value = true;
  try {
    const [, logs] = await Promise.all([
      userStore.fetchMe(),
      userStore.fetchLoginLogs(),
    ]);
    loginLogs.value = logs;
  } catch {
    // handled in request wrapper
  } finally {
    loadingLogs.value = false;
  }
});

function openBindModal(type: "phone" | "email"): void {
  bindType.value = type;
  bindTarget.value = "";
  bindCode.value = "";
  bindDevCode.value = "";
  showBindModal.value = true;
}

async function handleSendBindCode(): Promise<void> {
  const clean = bindTarget.value.trim();
  if (!clean) {
    uni.showToast({
      title: bindType.value === "phone" ? "请输入手机号" : "请输入邮箱地址",
      icon: "none",
    });
    return;
  }
  sendingBindCode.value = true;
  try {
    const res = await userStore.sendVerificationCode({
      target: clean,
      purpose: "bind_contact",
    });
    bindDevCode.value = res.dev_code || "";
    uni.showToast({ title: "验证码已生成", icon: "none" });
  } catch {
    // handled in wrapper
  } finally {
    sendingBindCode.value = false;
  }
}

async function submitBindContact(): Promise<void> {
  const cleanTarget = bindTarget.value.trim();
  const cleanCode = bindCode.value.trim();
  if (!cleanTarget || !cleanCode) {
    uni.showToast({ title: "请填写完整联系方式和验证码", icon: "none" });
    return;
  }
  savingBind.value = true;
  try {
    await userStore.bindContact({
      contact_type: bindType.value,
      target: cleanTarget,
      code: cleanCode,
    });
    showBindModal.value = false;
    uni.showToast({ title: "联系方式绑定成功", icon: "success" });
  } catch {
    // handled in wrapper
  } finally {
    savingBind.value = false;
  }
}

function openPasswordModal(): void {
  passwordForm.oldPassword = "";
  passwordForm.newPassword = "";
  passwordForm.confirmPassword = "";
  showPasswordModal.value = true;
}

async function submitChangePassword(): Promise<void> {
  if (!passwordForm.oldPassword) {
    uni.showToast({ title: "请输入原密码", icon: "none" });
    return;
  }
  if (passwordForm.newPassword.length < 6) {
    uni.showToast({ title: "新密码至少需要 6 位", icon: "none" });
    return;
  }
  if (passwordForm.newPassword !== passwordForm.confirmPassword) {
    uni.showToast({ title: "两次输入的新密码不一致", icon: "none" });
    return;
  }
  savingPassword.value = true;
  try {
    await userStore.changePassword(
      passwordForm.oldPassword,
      passwordForm.newPassword,
    );
    showPasswordModal.value = false;
    uni.showToast({ title: "密码已更新（其他会话已下线）", icon: "success" });
  } catch {
    // handled in wrapper
  } finally {
    savingPassword.value = false;
  }
}

function openDeactivateModal(): void {
  deactivatePassword.value = "";
  showDeactivateModal.value = true;
}

async function confirmDeactivate(): Promise<void> {
  if (!deactivatePassword.value) {
    uni.showToast({ title: "请输入当前登录密码确认", icon: "none" });
    return;
  }
  deactivating.value = true;
  try {
    await userStore.deactivateAccount(deactivatePassword.value);
    medicineStore.clearState();
    showDeactivateModal.value = false;
    uni.showToast({ title: "账号已注销", icon: "none" });
    setTimeout(() => {
      uni.reLaunch({ url: "/pages/login/index" });
    }, 300);
  } catch {
    // handled in wrapper
  } finally {
    deactivating.value = false;
  }
}

</script>

<template>
  <view v-if="ready" class="page-shell sec-page">
    <view v-if="showHomeFallback" class="nav-back-row">
      <text
        class="nav-back-text"
        @click="goHomeFallback('/pages/family/index')"
      >
        ⌂ 返回我的与家庭
      </text>
    </view>

    <!-- 账号绑定状态 -->
    <view class="card sec-card xs-fade-up">
      <view style="display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 4px">
        <text class="section-title" style="margin-bottom: 0">账号安全与绑定</text>
        <text class="nav-id-text">@{{ userStore.user?.username }}</text>
      </view>
      <text class="section-sub">
        已启用双凭证无感续期（Access + Refresh Token）与连续 5 次密码错误防暴力锁定保护
      </text>

      <view class="item-row">
        <view>
          <text class="item-label">手机号码</text>
          <text class="item-val">
            {{ userStore.user?.phone_bound ? userStore.user.phone_masked : "暂未绑定" }}
          </text>
        </view>
        <button
          class="btn-outline op-btn xs-pressable"
          @click="openBindModal('phone')"
        >
          {{ userStore.user?.phone_bound ? "换绑手机" : "立即绑定" }}
        </button>
      </view>

      <view class="divider" />

      <view class="item-row">
        <view>
          <text class="item-label">安全邮箱</text>
          <text class="item-val">
            {{ userStore.user?.email_bound ? userStore.user.email_masked : "暂未绑定" }}
          </text>
        </view>
        <button
          class="btn-outline op-btn xs-pressable"
          @click="openBindModal('email')"
        >
          {{ userStore.user?.email_bound ? "换绑邮箱" : "立即绑定" }}
        </button>
      </view>

      <view class="divider" />

      <view class="item-row">
        <view>
          <text class="item-label">登录密码</text>
          <text class="item-val">修改密码后将自动吊销其他设备旧凭证</text>
        </view>
        <button
          class="btn-outline op-btn xs-pressable"
          @click="openPasswordModal"
        >
          修改密码
        </button>
      </view>
    </view>

    <!-- 最近登录记录 -->
    <view class="card sec-card xs-fade-up" style="animation-delay: 50ms">
      <view class="section-head">
        <text class="section-title" style="margin-bottom: 0">最近登录记录</text>
        <text class="section-count">最近 {{ loginLogs.length }} 条</text>
      </view>

      <view v-if="loadingLogs && loginLogs.length === 0" class="empty-tip">
        <text>正在加载安全日志...</text>
      </view>

      <view v-else-if="loginLogs.length === 0" class="empty-tip">
        <text>暂无历史登录记录</text>
      </view>

      <view v-else class="log-list">
        <view v-for="row in loginLogs" :key="row.id" class="log-row">
          <view class="log-top">
            <view class="log-left">
              <text class="method-pill">
                {{ METHOD_LABEL[row.login_method] || row.login_method }}
              </text>
              <text class="client-pill">{{ row.client_type }}</text>
            </view>
            <text
              class="status-pill"
              :class="row.success ? 'is-ok' : 'is-fail'"
            >
              {{ row.success ? "成功" : "拦截/失败" }}
            </text>
          </view>
          <view class="log-meta">
            <text class="meta-text">{{ formatDateTime(row.created_at) }}</text>
            <text v-if="row.detail" class="meta-text">{{ row.detail }}</text>
          </view>
        </view>
      </view>
    </view>

    <!-- 危险操作区 -->
    <view class="card danger-card xs-fade-up" style="animation-delay: 100ms">
      <text class="section-title" style="color: #A61B1B">账号注销</text>
      <text class="section-sub">
        注销后将立即吊销全部登录凭证并解绑手机号/邮箱；若您是家庭唯一管理员，管理权限将自动移交至最早加入的活跃成员。
      </text>
      <button
        class="btn-danger-outline deactivate-btn xs-pressable"
        @click="openDeactivateModal"
      >
        申请永久注销当前账号
      </button>
    </view>

    <MedicalDisclaimer variant="compact" />

    <!-- 绑定手机 / 邮箱弹窗 -->
    <view
      v-if="showBindModal"
      class="modal-mask xs-mask-in"
      @click="!savingBind && (showBindModal = false)"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">
          {{ bindType === "phone" ? "绑定 / 更换手机号" : "绑定 / 更换安全邮箱" }}
        </text>
        <text class="modal-desc">
          绑定后可使用验证码快捷登录，也可用于找回登录密码
        </text>

        <view class="field-group">
          <text class="field-label">
            {{ bindType === "phone" ? "11 位手机号 *" : "邮箱地址 *" }}
          </text>
          <input
            v-model="bindTarget"
            class="modal-input"
            type="text"
            :placeholder="bindType === 'phone' ? '例如 13800138001' : '例如 user@example.com'"
          />
        </view>

        <view class="field-group">
          <text class="field-label">6 位验证码 *</text>
          <view class="code-row">
            <input
              v-model="bindCode"
              class="modal-input"
              type="text"
              maxlength="10"
              placeholder="输入验证码"
            />
            <button
              class="btn-outline send-code-btn xs-pressable"
              :disabled="sendingBindCode"
              @click="handleSendBindCode"
            >
              {{ sendingBindCode ? "发送中..." : "获取验证码" }}
            </button>
          </view>
        </view>

        <view
          v-if="bindDevCode"
          class="dev-code-box xs-pressable"
          @click="bindCode = bindDevCode"
        >
          <text class="dev-code-text">
            演示环境验证码：{{ bindDevCode }}（点击一键填入）
          </text>
        </view>

        <view class="modal-footer">
          <button class="btn-outline modal-btn" @click="showBindModal = false">
            取消
          </button>
          <button
            class="btn-primary modal-btn xs-pressable"
            :disabled="savingBind"
            @click="submitBindContact"
          >
            {{ savingBind ? "验证中..." : "确认绑定" }}
          </button>
        </view>
      </view>
    </view>

    <!-- 修改密码弹窗 -->
    <view
      v-if="showPasswordModal"
      class="modal-mask xs-mask-in"
      @click="!savingPassword && (showPasswordModal = false)"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">修改登录密码</text>
        <text class="modal-desc">
          为保障家庭药箱数据安全，请先验证原密码
        </text>

        <view class="field-group">
          <text class="field-label">原密码 *</text>
          <input
            v-model="passwordForm.oldPassword"
            class="modal-input"
            type="password"
            password
            placeholder="请输入当前密码"
          />
        </view>

        <view class="field-group">
          <text class="field-label">新密码 *</text>
          <input
            v-model="passwordForm.newPassword"
            class="modal-input"
            type="password"
            password
            placeholder="请设置新密码（至少 6 位）"
          />
        </view>

        <view class="field-group">
          <text class="field-label">确认新密码 *</text>
          <input
            v-model="passwordForm.confirmPassword"
            class="modal-input"
            type="password"
            password
            placeholder="请再次输入新密码"
            @confirm="submitChangePassword"
          />
        </view>

        <view class="modal-footer">
          <button
            class="btn-outline modal-btn"
            @click="showPasswordModal = false"
          >
            取消
          </button>
          <button
            class="btn-primary modal-btn xs-pressable"
            :disabled="savingPassword"
            @click="submitChangePassword"
          >
            {{ savingPassword ? "提交中..." : "确认修改" }}
          </button>
        </view>
      </view>
    </view>

    <!-- 注销确认弹窗 -->
    <view
      v-if="showDeactivateModal"
      class="modal-mask xs-mask-in"
      @click="!deactivating && (showDeactivateModal = false)"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title" style="color: #A61B1B">永久注销账号确认</text>
        <text class="modal-desc">
          注销后该用户名将不可再次登录，所有登录会话立即失效。请输入当前密码确认操作：
        </text>

        <view class="field-group">
          <text class="field-label">当前登录密码 *</text>
          <input
            v-model="deactivatePassword"
            class="modal-input"
            type="password"
            password
            placeholder="请输入密码以确认注销"
            @confirm="confirmDeactivate"
          />
        </view>

        <view class="modal-footer">
          <button
            class="btn-outline modal-btn"
            @click="showDeactivateModal = false"
          >
            取消
          </button>
          <button
            class="btn-danger-outline modal-btn"
            style="height: 42px; line-height: 40px"
            :disabled="deactivating"
            @click="confirmDeactivate"
          >
            {{ deactivating ? "注销中..." : "确认注销" }}
          </button>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.sec-page {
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

.nav-id-text {
  font-size: 12px;
  color: var(--text-muted);
}

.sec-card,
.danger-card {
  margin-bottom: 12px;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.section-title {
  display: block;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 4px;
}

.section-sub {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 12px;
}

.section-count {
  font-size: 12px;
  color: var(--text-muted);
}

.item-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 0;
}

.item-label {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.item-val {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.op-btn {
  height: 34px;
  line-height: 32px;
  font-size: 12px;
  padding: 0 12px;
  flex-shrink: 0;
}

.divider {
  height: 1px;
  background-color: #EDF3F0;
  margin: 8px 0;
}

.empty-tip {
  padding: 20px 0;
  text-align: center;
  font-size: 12px;
  color: var(--text-muted);
}

.log-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.log-row {
  background-color: #F8FAF9;
  border-radius: 8px;
  padding: 9px 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.log-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.log-left {
  display: flex;
  align-items: center;
  gap: 6px;
}

.method-pill {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-main);
}

.client-pill {
  font-size: 10px;
  font-weight: 600;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 1px 6px;
  border-radius: 6px;
}

.status-pill {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}

.status-pill.is-ok {
  color: var(--status-safe);
  background-color: var(--status-safe-bg);
}

.status-pill.is-fail {
  color: var(--status-urgent);
  background-color: var(--status-urgent-bg);
}

.log-meta {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.meta-text {
  font-size: 11px;
  color: var(--text-muted);
}

.deactivate-btn {
  width: 100%;
  height: 38px;
  line-height: 36px;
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
  max-width: 440px;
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
  margin-bottom: 14px;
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
  height: 40px;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 12px;
  font-size: 14px;
  color: var(--text-main);
  background-color: #F9FBFA;
}

.code-row {
  display: flex;
  gap: 8px;
  align-items: center;
}

.send-code-btn {
  height: 40px;
  line-height: 38px;
  font-size: 12px;
  padding: 0 12px;
  flex-shrink: 0;
  white-space: nowrap;
}

.dev-code-box {
  background-color: #FEF3C7;
  border: 1px solid #F2D3A0;
  border-radius: 8px;
  padding: 8px 10px;
  margin-bottom: 12px;
  cursor: pointer;
}

.dev-code-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-warning);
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
