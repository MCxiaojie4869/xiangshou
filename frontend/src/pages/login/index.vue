<script setup lang="ts">
import { reactive, ref } from "vue";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();

type AuthMode = "login" | "code" | "register";
const mode = ref<AuthMode>("login");

// Password / Register state
const username = ref("");
const nickname = ref("");
const relationLabel = ref("");
const contactPhone = ref("");
const password = ref("");
const submitting = ref(false);

// Code login state
const codeTarget = ref("");
const codeInput = ref("");
const sendingCode = ref(false);
const codeCountdown = ref(0);
const devCodeHint = ref("");
let countdownTimer: ReturnType<typeof setInterval> | null = null;

// Reset password modal state
const showResetModal = ref(false);
const resetForm = reactive({
  target: "",
  code: "",
  newPassword: "",
  confirmPassword: "",
});
const sendingResetCode = ref(false);
const resetDevCode = ref("");
const resettingPassword = ref(false);

// Full disclaimer modal
const showDisclaimerModal = ref(false);

function switchMode(nextMode: AuthMode): void {
  mode.value = nextMode;
}

function startCountdown(seconds = 60): void {
  if (countdownTimer) clearInterval(countdownTimer);
  codeCountdown.value = seconds;
  countdownTimer = setInterval(() => {
    codeCountdown.value -= 1;
    if (codeCountdown.value <= 0 && countdownTimer) {
      clearInterval(countdownTimer);
      countdownTimer = null;
    }
  }, 1000);
}

function fillDemo(user: "admin" | "member"): void {
  mode.value = "login";
  username.value = user;
  password.value = "123456";
  uni.showToast({
    title: `已填入 ${user} 演示账号`,
    icon: "none",
  });
}

async function handleSendLoginCode(): Promise<void> {
  const clean = codeTarget.value.trim();
  if (!clean) {
    uni.showToast({ title: "请输入已绑定的手机号或邮箱", icon: "none" });
    return;
  }
  sendingCode.value = true;
  try {
    const res = await userStore.sendVerificationCode({
      target: clean,
      purpose: "login",
    });
    devCodeHint.value = res.dev_code || "";
    startCountdown(60);
    uni.showToast({ title: res.message, icon: "none", duration: 2200 });
  } catch {
    // error toast handled in request wrapper
  } finally {
    sendingCode.value = false;
  }
}

async function handleSubmit(): Promise<void> {
  if (mode.value === "code") {
    const cleanTarget = codeTarget.value.trim();
    const cleanCode = codeInput.value.trim();
    if (!cleanTarget) {
      uni.showToast({ title: "请输入手机号或邮箱", icon: "none" });
      return;
    }
    if (!cleanCode) {
      uni.showToast({ title: "请输入 6 位验证码", icon: "none" });
      return;
    }
    submitting.value = true;
    try {
      await userStore.loginWithCode({ target: cleanTarget, code: cleanCode });
      uni.showToast({ title: "登录成功", icon: "success" });
      setTimeout(() => {
        uni.reLaunch({ url: "/pages/home/index" });
      }, 200);
    } catch {
      // handled in request wrapper
    } finally {
      submitting.value = false;
    }
    return;
  }

  const cleanUsername = username.value.trim();
  const cleanNickname = nickname.value.trim();

  if (!cleanUsername) {
    uni.showToast({
      title: mode.value === "login" ? "请输入账号/手机号/邮箱" : "请输入用户名",
      icon: "none",
    });
    return;
  }
  if (mode.value === "register" && cleanUsername.length < 3) {
    uni.showToast({ title: "用户名至少需要 3 个字符", icon: "none" });
    return;
  }
  if (!password.value) {
    uni.showToast({ title: "请输入密码", icon: "none" });
    return;
  }
  if (mode.value === "register" && password.value.length < 6) {
    uni.showToast({ title: "密码至少需要 6 位", icon: "none" });
    return;
  }

  submitting.value = true;
  try {
    if (mode.value === "login") {
      await userStore.login({ username: cleanUsername, password: password.value });
      uni.showToast({ title: "登录成功", icon: "success" });
    } else {
      await userStore.register({
        username: cleanUsername,
        password: password.value,
        nickname: cleanNickname || undefined,
        relation_label: relationLabel.value.trim() || undefined,
        phone: contactPhone.value.trim() || undefined,
      });
      uni.showToast({ title: "注册成功，已创建家庭药箱", icon: "success" });
    }
    setTimeout(() => {
      uni.reLaunch({ url: "/pages/home/index" });
    }, 200);
  } catch {
    // request wrapper displays API errors
  } finally {
    submitting.value = false;
  }
}

async function quickAdminLogin(): Promise<void> {
  mode.value = "login";
  username.value = "admin";
  password.value = "123456";
  await handleSubmit();
}

function openResetModal(): void {
  resetForm.target = username.value.trim() || codeTarget.value.trim();
  resetForm.code = "";
  resetForm.newPassword = "";
  resetForm.confirmPassword = "";
  resetDevCode.value = "";
  showResetModal.value = true;
}

async function handleSendResetCode(): Promise<void> {
  const clean = resetForm.target.trim();
  if (!clean) {
    uni.showToast({ title: "请输入用户名、绑定手机号或邮箱", icon: "none" });
    return;
  }
  sendingResetCode.value = true;
  try {
    const res = await userStore.sendVerificationCode({
      target: clean,
      purpose: "reset_password",
    });
    resetDevCode.value = res.dev_code || "";
    uni.showToast({ title: "重置验证码已生成", icon: "none" });
  } catch {
    // handled by wrapper
  } finally {
    sendingResetCode.value = false;
  }
}

async function submitResetPassword(): Promise<void> {
  const cleanTarget = resetForm.target.trim();
  const cleanCode = resetForm.code.trim();
  if (!cleanTarget || !cleanCode) {
    uni.showToast({ title: "请先获取并填写验证码", icon: "none" });
    return;
  }
  if (resetForm.newPassword.length < 6) {
    uni.showToast({ title: "新密码至少需要 6 位", icon: "none" });
    return;
  }
  if (resetForm.newPassword !== resetForm.confirmPassword) {
    uni.showToast({ title: "两次输入的新密码不一致", icon: "none" });
    return;
  }
  resettingPassword.value = true;
  try {
    await userStore.resetPassword({
      target: cleanTarget,
      code: cleanCode,
      new_password: resetForm.newPassword,
    });
    showResetModal.value = false;
    mode.value = "login";
    username.value = cleanTarget;
    password.value = "";
    uni.showToast({ title: "密码已重置，请登录", icon: "success" });
  } catch {
    // handled by wrapper
  } finally {
    resettingPassword.value = false;
  }
}
</script>

<template>
  <view class="login-page">
    <view class="brand-header xs-fade-up">
      <view class="hero-frame xs-float">
        <image
          src="/static/banners/login-hero.jpg"
          class="hero-img"
          mode="aspectFill"
        />
      </view>
      <text class="brand-title">箱守 XiangShou</text>
      <text class="brand-subtitle">家庭智能药箱管理系统 · 守住每一粒药的有效期</text>
    </view>

    <view class="card auth-card xs-fade-up" style="animation-delay: 80ms">
      <view class="mode-tabs">
        <view
          class="mode-tab"
          :class="{ 'is-active': mode === 'login' }"
          @click="switchMode('login')"
        >
          <text>密码登录</text>
        </view>
        <view
          class="mode-tab"
          :class="{ 'is-active': mode === 'code' }"
          @click="switchMode('code')"
        >
          <text>验证码登录</text>
        </view>
        <view
          class="mode-tab"
          :class="{ 'is-active': mode === 'register' }"
          @click="switchMode('register')"
        >
          <text>新用户注册</text>
        </view>
      </view>

      <!-- 验证码快捷登录 -->
      <template v-if="mode === 'code'">
        <view class="form-group">
          <text class="form-label">绑定手机号 / 邮箱</text>
          <input
            v-model="codeTarget"
            class="form-input"
            type="text"
            placeholder="演示可用 13800138000 或 admin@xiangshou.demo"
            confirm-type="next"
          />
        </view>

        <view class="form-group">
          <text class="form-label">6 位验证码</text>
          <view class="code-row">
            <input
              v-model="codeInput"
              class="form-input code-input"
              type="text"
              maxlength="10"
              placeholder="输入 6 位验证码"
              confirm-type="done"
              @confirm="handleSubmit"
            />
            <button
              class="btn-outline send-code-btn xs-pressable"
              :disabled="sendingCode || codeCountdown > 0"
              @click="handleSendLoginCode"
            >
              {{
                sendingCode
                  ? "发送中..."
                  : codeCountdown > 0
                    ? `${codeCountdown}s`
                    : "获取验证码"
              }}
            </button>
          </view>
        </view>

        <view
          v-if="devCodeHint"
          class="dev-code-box xs-pressable"
          @click="codeInput = devCodeHint"
        >
          <text class="dev-code-text">
            演示环境验证码：{{ devCodeHint }}（点击一键填入）
          </text>
        </view>
      </template>

      <!-- 密码登录 / 注册 -->
      <template v-else>
        <view class="form-group">
          <text class="form-label">
            {{ mode === "login" ? "用户名 / 绑定手机 / 邮箱" : "用户名" }}
          </text>
          <input
            v-model="username"
            class="form-input"
            type="text"
            :placeholder="
              mode === 'register'
                ? '请输入用户名（至少3位）'
                : '支持用户名、已绑定手机号或邮箱'
            "
            confirm-type="next"
          />
        </view>

        <template v-if="mode === 'register'">
          <view class="form-group">
            <text class="form-label">家庭昵称（选填）</text>
            <input
              v-model="nickname"
              class="form-input"
              type="text"
              placeholder="如：爸爸、妈妈、张医生"
              confirm-type="next"
            />
          </view>

          <view class="form-row-two">
            <view class="form-group flex-1">
              <text class="form-label">家庭角色（选填）</text>
              <input
                v-model="relationLabel"
                class="form-input"
                type="text"
                placeholder="如：本人/妈妈"
                confirm-type="next"
              />
            </view>
            <view class="form-group flex-1">
              <text class="form-label">手机号（选填）</text>
              <input
                v-model="contactPhone"
                class="form-input"
                type="text"
                placeholder="11位手机号"
                confirm-type="next"
              />
            </view>
          </view>
        </template>

        <view class="form-group">
          <view class="label-between">
            <text class="form-label" style="margin-bottom: 0">密码</text>
            <text
              v-if="mode === 'login'"
              class="forgot-link"
              @click="openResetModal"
            >
              忘记密码？
            </text>
          </view>
          <input
            v-model="password"
            class="form-input"
            type="password"
            password
            :placeholder="mode === 'register' ? '请设置密码（至少6位）' : '请输入密码'"
            confirm-type="done"
            @confirm="handleSubmit"
          />
        </view>
      </template>

      <button
        class="btn-primary submit-btn xs-pressable"
        :disabled="submitting"
        @click="handleSubmit"
      >
        {{
          submitting
            ? "处理中..."
            : mode === "register"
              ? "注册并创建家庭药箱"
              : "登录药箱"
        }}
      </button>
    </view>

    <view class="card demo-card xs-fade-up" style="animation-delay: 150ms">
      <view class="demo-header">
        <text class="demo-title">答辩演示快捷入口</text>
        <text class="demo-tag">Demo</text>
      </view>
      <text class="demo-desc">
        预置 18 种常见家庭药品、150 条标准药库与 4 份成员健康档案（邀请码 XS2026）：
      </text>

      <view class="demo-btn-row">
        <button class="demo-fill-btn xs-pressable" @click="fillDemo('admin')">
          填入管理员账号 (admin / 123456)
        </button>
        <button class="demo-fill-btn xs-pressable" @click="fillDemo('member')">
          填入家人账号 (member / 123456)
        </button>
      </view>

      <button
        class="btn-outline quick-login-btn xs-pressable"
        :disabled="submitting"
        @click="quickAdminLogin"
      >
        一键体验管理员登录
      </button>
    </view>

    <view class="disclaimer-wrap xs-fade-up" style="animation-delay: 200ms">
      <MedicalDisclaimer variant="compact" />
      <text class="disclaimer-detail-link" @click="showDisclaimerModal = true">
        查看完整《用药安全与免责声明》 ›
      </text>
    </view>

    <!-- 找回密码弹窗 -->
    <view
      v-if="showResetModal"
      class="modal-mask xs-mask-in"
      @click="!resettingPassword && (showResetModal = false)"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <text class="modal-title">找回 / 重置登录密码</text>
        <text class="modal-desc">
          输入已注册用户名或绑定手机号/邮箱，通过验证码安全重置密码
        </text>

        <view class="form-group">
          <text class="form-label">账号 / 手机号 / 邮箱</text>
          <input
            v-model="resetForm.target"
            class="form-input"
            type="text"
            placeholder="例如 admin 或 13800138000"
          />
        </view>

        <view class="form-group">
          <text class="form-label">验证码</text>
          <view class="code-row">
            <input
              v-model="resetForm.code"
              class="form-input code-input"
              type="text"
              maxlength="10"
              placeholder="输入 6 位验证码"
            />
            <button
              class="btn-outline send-code-btn xs-pressable"
              :disabled="sendingResetCode"
              @click="handleSendResetCode"
            >
              {{ sendingResetCode ? "生成中..." : "获取验证码" }}
            </button>
          </view>
        </view>

        <view
          v-if="resetDevCode"
          class="dev-code-box xs-pressable"
          @click="resetForm.code = resetDevCode"
        >
          <text class="dev-code-text">
            演示环境验证码：{{ resetDevCode }}（点击一键填入）
          </text>
        </view>

        <view class="form-group">
          <text class="form-label">新密码</text>
          <input
            v-model="resetForm.newPassword"
            class="form-input"
            type="password"
            password
            placeholder="请设置新密码（至少 6 位）"
          />
        </view>

        <view class="form-group">
          <text class="form-label">确认新密码</text>
          <input
            v-model="resetForm.confirmPassword"
            class="form-input"
            type="password"
            password
            placeholder="请再次输入新密码"
            @confirm="submitResetPassword"
          />
        </view>

        <view class="modal-footer">
          <button
            class="btn-outline modal-btn"
            @click="showResetModal = false"
          >
            取消
          </button>
          <button
            class="btn-primary modal-btn xs-pressable"
            :disabled="resettingPassword"
            @click="submitResetPassword"
          >
            {{ resettingPassword ? "提交中..." : "确认重置" }}
          </button>
        </view>
      </view>
    </view>

    <!-- 完整免责声明弹窗 -->
    <view
      v-if="showDisclaimerModal"
      class="modal-mask xs-mask-in"
      @click="showDisclaimerModal = false"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <MedicalDisclaimer variant="card" />
        <view class="disclaimer-extra">
          <text class="disclaimer-item">1. 效期预警与开封折算依赖您录入的包装日期与实际开封时间，实际服药前请再三核对药盒钢印批号与性状。</text>
          <text class="disclaimer-item">2. AI 拍照识药、语音/对话及安全提示仅用于家庭药箱整理辅助，禁止将其当作医生处方依据。</text>
          <text class="disclaimer-item">3. 儿童、孕妇、哺乳期妇女、老年人及慢性病患者用药需严格遵医嘱；如发生误服或剧烈不适，请立刻就医或拨打 120。</text>
        </view>
        <button
          class="btn-primary submit-btn"
          style="margin-top: 12px"
          @click="showDisclaimerModal = false"
        >
          我已知晓并同意
        </button>
      </view>
    </view>
  </view>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  background-color: var(--bg-page);
  padding: 20px 16px 32px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.brand-header {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 4px 0 2px;
}

.hero-frame {
  width: 96px;
  height: 96px;
  border-radius: 28px;
  overflow: hidden;
  border: 2px solid #D5EAE6;
  box-shadow: 0 8px 20px rgba(13, 122, 111, 0.14);
  margin-bottom: 10px;
}

.hero-img {
  width: 100%;
  height: 100%;
}

.brand-title {
  font-size: 22px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.brand-subtitle {
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.auth-card {
  padding: 16px;
}

.mode-tabs {
  display: flex;
  background-color: #EEF3F1;
  border-radius: 10px;
  padding: 4px;
  margin-bottom: 16px;
  gap: 4px;
}

.mode-tab {
  flex: 1;
  height: 36px;
  line-height: 36px;
  text-align: center;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  cursor: pointer;
  transition: background-color 0.2s ease, color 0.2s ease;
}

.mode-tab.is-active {
  background-color: #FFFFFF;
  color: var(--color-primary-dark);
  box-shadow: 0 1px 4px rgba(17, 24, 22, 0.08);
}

.form-row-two {
  display: flex;
  gap: 8px;
}

.flex-1 {
  flex: 1;
  min-width: 0;
}

.form-group {
  margin-bottom: 14px;
}

.label-between {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.form-label {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 6px;
}

.forgot-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  cursor: pointer;
}

.form-input {
  width: 100%;
  height: 42px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 10px;
  padding: 0 12px;
  font-size: 14px;
  color: var(--text-main);
}

.code-row {
  display: flex;
  gap: 8px;
  align-items: center;
}

.code-input {
  flex: 1;
}

.send-code-btn {
  height: 42px;
  line-height: 40px;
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

.submit-btn {
  width: 100%;
  margin-top: 6px;
}

.demo-card {
  background-color: #FBFDFC;
}

.demo-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.demo-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.demo-tag {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
}

.demo-desc {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 10px;
}

.demo-btn-row {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 10px;
}

.demo-fill-btn {
  margin: 0;
  height: 36px;
  line-height: 34px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-main);
}

.quick-login-btn {
  width: 100%;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
}

.disclaimer-wrap {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.disclaimer-detail-link {
  text-align: center;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  cursor: pointer;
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

.modal-footer {
  display: flex;
  gap: 10px;
  margin-top: 8px;
}

.modal-btn {
  flex: 1;
}

.disclaimer-extra {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 12px;
}

.disclaimer-item {
  display: block;
  font-size: 12px;
  line-height: 1.55;
  color: var(--text-secondary);
}
</style>
