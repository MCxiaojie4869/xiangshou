<script setup lang="ts">
import { onUnmounted, reactive, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { getCaptchaApi } from "@/api/auth";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();

type AuthMode = "login" | "code" | "register";
const mode = ref<AuthMode>("login");

// Password login & phone-required registration state
const accountInput = ref("");
const regPhone = ref("");
const nickname = ref("");
const relationLabel = ref("");
const password = ref("");
const showPassword = ref(false);
const submitting = ref(false);

// Graphic captcha (4-char alphanumeric PNG)
const captchaId = ref("");
const captchaImage = ref("");
const captchaCode = ref("");
const loadingCaptcha = ref(false);

// SMS/Demo code login state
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

const PHONE_REG = /^1[3-9]\d{9}$/;

async function refreshCaptcha(): Promise<void> {
  if (loadingCaptcha.value) return;
  loadingCaptcha.value = true;
  try {
    const res = await getCaptchaApi();
    captchaId.value = res.captcha_id;
    captchaImage.value = res.image_base64;
    captchaCode.value = "";
  } catch {
    // ignore transient network failure
  } finally {
    loadingCaptcha.value = false;
  }
}

onShow(() => {
  refreshCaptcha();
});

onUnmounted(() => {
  if (countdownTimer) {
    clearInterval(countdownTimer);
    countdownTimer = null;
  }
});

function switchMode(nextMode: AuthMode): void {
  if (mode.value === nextMode) return;
  mode.value = nextMode;
  refreshCaptcha();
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
  accountInput.value = user === "admin" ? "13800138000" : "13900139000";
  password.value = "123456";
  uni.showToast({
    title: `已填入${user === "admin" ? "管理员" : "家人"}手机号，请输入图形码或直接一键登录`,
    icon: "none",
  });
}

function validateCaptchaInput(): boolean {
  const clean = captchaCode.value.trim();
  if (!captchaId.value) {
    uni.showToast({ title: "图形验证码加载中，请点击图片刷新", icon: "none" });
    refreshCaptcha();
    return false;
  }
  if (clean.length < 4) {
    uni.showToast({ title: "请输入 4 位图形验证码", icon: "none" });
    return false;
  }
  return true;
}

async function handleSendLoginCode(): Promise<void> {
  const clean = codeTarget.value.trim();
  if (!clean) {
    uni.showToast({ title: "请输入已绑定的手机号或邮箱", icon: "none" });
    return;
  }
  if (!validateCaptchaInput()) return;
  sendingCode.value = true;
  try {
    const res = await userStore.sendVerificationCode({
      target: clean,
      purpose: "login",
      captcha_id: captchaId.value,
      captcha_code: captchaCode.value.trim(),
    });
    devCodeHint.value = res.dev_code || "";
    startCountdown(60);
    uni.showToast({ title: res.message, icon: "none", duration: 2200 });
  } catch {
    // error toast handled in request wrapper
  } finally {
    sendingCode.value = false;
    refreshCaptcha();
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
      uni.showToast({ title: "请输入 6 位动态验证码", icon: "none" });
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

  if (mode.value === "register") {
    const cleanPhone = regPhone.value.trim();
    if (!PHONE_REG.test(cleanPhone)) {
      uni.showToast({ title: "请输入正确的 11 位中国大陆手机号", icon: "none" });
      return;
    }
    if (!password.value || password.value.length < 6) {
      uni.showToast({ title: "请设置至少 6 位登录密码", icon: "none" });
      return;
    }
    if (!validateCaptchaInput()) return;

    submitting.value = true;
    try {
      await userStore.register({
        phone: cleanPhone,
        password: password.value,
        nickname: nickname.value.trim() || undefined,
        relation_label: relationLabel.value.trim() || undefined,
        captcha_id: captchaId.value,
        captcha_code: captchaCode.value.trim(),
      });
      uni.showToast({ title: "注册成功，已创建家庭药箱", icon: "success" });
      setTimeout(() => {
        uni.reLaunch({ url: "/pages/home/index" });
      }, 200);
    } catch {
      refreshCaptcha();
    } finally {
      submitting.value = false;
    }
    return;
  }

  // Password login
  const cleanAccount = accountInput.value.trim();
  if (!cleanAccount) {
    uni.showToast({ title: "请输入手机号、邮箱或账号", icon: "none" });
    return;
  }
  if (!password.value) {
    uni.showToast({ title: "请输入登录密码", icon: "none" });
    return;
  }
  if (!validateCaptchaInput()) return;

  submitting.value = true;
  try {
    await userStore.login({
      username: cleanAccount,
      password: password.value,
      captcha_id: captchaId.value,
      captcha_code: captchaCode.value.trim(),
    });
    uni.showToast({ title: "登录成功", icon: "success" });
    setTimeout(() => {
      uni.reLaunch({ url: "/pages/home/index" });
    }, 200);
  } catch {
    refreshCaptcha();
  } finally {
    submitting.value = false;
  }
}

async function quickAdminLogin(): Promise<void> {
  if (submitting.value) return;
  submitting.value = true;
  try {
    await userStore.login({
      username: "13800138000",
      password: "123456",
    });
    uni.showToast({ title: "演示管理员登录成功", icon: "success" });
    setTimeout(() => {
      uni.reLaunch({ url: "/pages/home/index" });
    }, 200);
  } catch {
    // request wrapper displays API errors
  } finally {
    submitting.value = false;
  }
}

function openResetModal(): void {
  resetForm.target = accountInput.value.trim() || codeTarget.value.trim();
  resetForm.code = "";
  resetForm.newPassword = "";
  resetForm.confirmPassword = "";
  resetDevCode.value = "";
  showResetModal.value = true;
}

async function handleSendResetCode(): Promise<void> {
  const clean = resetForm.target.trim();
  if (!clean) {
    uni.showToast({ title: "请输入注册手机号、绑定邮箱或账号", icon: "none" });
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
    accountInput.value = cleanTarget;
    password.value = "";
    refreshCaptcha();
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
    <!-- 深青曲线品牌氛围头区 -->
    <view class="hero-header xs-fade-up">
      <view class="hero-glow hero-glow-a" />
      <view class="hero-glow hero-glow-b" />
      <view class="hero-brand-inner">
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
    </view>

    <!-- 悬浮主认证卡片 -->
    <view class="login-body">
      <view class="card auth-card xs-fade-up" style="animation-delay: 60ms">
        <view class="mode-tabs">
          <view
            class="mode-tab"
            :class="{ 'is-active': mode === 'login' }"
            data-testid="auth-tab-login"
            @click="switchMode('login')"
          >
            <text>密码登录</text>
          </view>
          <view
            class="mode-tab"
            :class="{ 'is-active': mode === 'code' }"
            data-testid="auth-tab-code"
            @click="switchMode('code')"
          >
            <text>验证码登录</text>
          </view>
          <view
            class="mode-tab"
            :class="{ 'is-active': mode === 'register' }"
            data-testid="auth-tab-register"
            @click="switchMode('register')"
          >
            <text>新用户注册</text>
          </view>
        </view>

        <!-- ==================== Tab 2: 验证码快捷登录 ==================== -->
        <template v-if="mode === 'code'">
          <view class="form-group">
            <text class="form-label">绑定手机号 / 邮箱 *</text>
            <view class="input-shell">
              <text class="input-icon">📱</text>
              <input
                v-model="codeTarget"
                class="shell-input"
                type="text"
                placeholder="演示可用 13800138000"
                confirm-type="next"
              />
            </view>
          </view>

          <view class="form-group">
            <text class="form-label">图形验证码（防止刷取短信）*</text>
            <view class="captcha-row">
              <view class="input-shell flex-1">
                <text class="input-icon">🛡</text>
                <input
                  v-model="captchaCode"
                  class="shell-input captcha-text-input"
                  type="text"
                  maxlength="4"
                  data-testid="captcha-input"
                  placeholder="4位字母/数字"
                />
              </view>
              <view
                class="captcha-box xs-pressable"
                data-testid="captcha-image"
                @click="refreshCaptcha"
              >
                <image
                  v-if="captchaImage"
                  :src="captchaImage"
                  mode="aspectFit"
                  class="captcha-img"
                />
                <text v-else class="captcha-loading">加载中...</text>
                <text class="captcha-refresh-tip">点击换一张</text>
              </view>
            </view>
          </view>

          <view class="form-group">
            <text class="form-label">6 位动态验证码 *</text>
            <view class="code-row">
              <view class="input-shell flex-1">
                <text class="input-icon">💬</text>
                <input
                  v-model="codeInput"
                  class="shell-input"
                  type="text"
                  maxlength="10"
                  placeholder="输入 6 位动态验证码"
                  confirm-type="done"
                  @confirm="handleSubmit"
                />
              </view>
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
              演示环境动态码：{{ devCodeHint }}（点击一键填入）
            </text>
          </view>
        </template>

        <!-- ==================== Tab 3: 新用户注册（手机号必填，无用户名） ==================== -->
        <template v-else-if="mode === 'register'">
          <view class="form-group">
            <view class="label-between">
              <text class="form-label" style="margin-bottom: 0">手机号码 *</text>
              <text class="form-tip">唯一登录凭证，防止重名</text>
            </view>
            <view class="input-shell">
              <text class="input-icon">📱</text>
              <input
                v-model="regPhone"
                class="shell-input"
                type="number"
                maxlength="11"
                data-testid="reg-phone-input"
                placeholder="请输入 11 位手机号码"
                confirm-type="next"
              />
            </view>
          </view>

          <view class="form-group">
            <text class="form-label">设置密码 *</text>
            <view class="input-shell">
              <text class="input-icon">🔒</text>
              <input
                v-model="password"
                class="shell-input"
                :type="showPassword ? 'text' : 'password'"
                :password="!showPassword"
                placeholder="请设置密码（至少 6 位）"
                confirm-type="next"
              />
              <text
                class="pwd-eye"
                @click="showPassword = !showPassword"
              >
                {{ showPassword ? "隐藏" : "显示" }}
              </text>
            </view>
          </view>

          <view class="form-group">
            <text class="form-label">图形验证码 *</text>
            <view class="captcha-row">
              <view class="input-shell flex-1">
                <text class="input-icon">🛡</text>
                <input
                  v-model="captchaCode"
                  class="shell-input captcha-text-input"
                  type="text"
                  maxlength="4"
                  data-testid="captcha-input"
                  placeholder="4位字母/数字"
                />
              </view>
              <view
                class="captcha-box xs-pressable"
                data-testid="captcha-image"
                @click="refreshCaptcha"
              >
                <image
                  v-if="captchaImage"
                  :src="captchaImage"
                  mode="aspectFit"
                  class="captcha-img"
                />
                <text v-else class="captcha-loading">加载中...</text>
                <text class="captcha-refresh-tip">点击换一张</text>
              </view>
            </view>
          </view>

          <view class="form-row-two">
            <view class="form-group flex-1" style="margin-bottom: 10px">
              <text class="form-label">家庭昵称（可重名）</text>
              <view class="input-shell">
                <input
                  v-model="nickname"
                  class="shell-input"
                  type="text"
                  placeholder="如：张妈妈"
                  confirm-type="next"
                />
              </view>
            </view>
            <view class="form-group flex-1" style="margin-bottom: 10px">
              <text class="form-label">家庭角色（选填）</text>
              <view class="input-shell">
                <input
                  v-model="relationLabel"
                  class="shell-input"
                  type="text"
                  placeholder="如：本人/妈妈"
                  confirm-type="done"
                  @confirm="handleSubmit"
                />
              </view>
            </view>
          </view>
        </template>

        <!-- ==================== Tab 1: 密码登录 ==================== -->
        <template v-else>
          <view class="form-group">
            <text class="form-label">手机号码 / 邮箱 *</text>
            <view class="input-shell">
              <text class="input-icon">📱</text>
              <input
                v-model="accountInput"
                class="shell-input"
                type="text"
                data-testid="login-account-input"
                placeholder="请输入注册手机号（兼容邮箱或旧账号）"
                confirm-type="next"
              />
            </view>
          </view>

          <view class="form-group">
            <view class="label-between">
              <text class="form-label" style="margin-bottom: 0">登录密码 *</text>
              <text class="forgot-link" @click="openResetModal">
                忘记密码？
              </text>
            </view>
            <view class="input-shell">
              <text class="input-icon">🔒</text>
              <input
                v-model="password"
                class="shell-input"
                :type="showPassword ? 'text' : 'password'"
                :password="!showPassword"
                data-testid="login-password-input"
                placeholder="请输入登录密码"
                confirm-type="next"
              />
              <text
                class="pwd-eye"
                @click="showPassword = !showPassword"
              >
                {{ showPassword ? "隐藏" : "显示" }}
              </text>
            </view>
          </view>

          <view class="form-group">
            <text class="form-label">图形验证码 *</text>
            <view class="captcha-row">
              <view class="input-shell flex-1">
                <text class="input-icon">🛡</text>
                <input
                  v-model="captchaCode"
                  class="shell-input captcha-text-input"
                  type="text"
                  maxlength="4"
                  data-testid="captcha-input"
                  placeholder="4位字母/数字"
                  confirm-type="done"
                  @confirm="handleSubmit"
                />
              </view>
              <view
                class="captcha-box xs-pressable"
                data-testid="captcha-image"
                @click="refreshCaptcha"
              >
                <image
                  v-if="captchaImage"
                  :src="captchaImage"
                  mode="aspectFit"
                  class="captcha-img"
                />
                <text v-else class="captcha-loading">加载中...</text>
                <text class="captcha-refresh-tip">点击换一张</text>
              </view>
            </view>
          </view>
        </template>

        <button
          class="btn-primary submit-btn xs-pressable"
          :disabled="submitting"
          data-testid="auth-submit-btn"
          @click="handleSubmit"
        >
          {{
            submitting
              ? "处理中..."
              : mode === "register"
                ? "注册并创建家庭药箱"
                : "安全登录药箱"
          }}
        </button>
      </view>

      <!-- 克制紧凑的答辩演示快捷入口 -->
      <view class="card demo-card xs-fade-up" style="animation-delay: 120ms">
        <view class="demo-header">
          <text class="demo-title">答辩演示快捷入口</text>
          <text class="demo-tag">30 药种 · 15 实物图</text>
        </view>
        <text class="demo-desc">
          预置 30 种常见家庭药品、15 张实拍图、1020 条标准药库与超 3600 条全库记录（邀请码 XS2026）：
        </text>

        <view class="demo-btn-row">
          <button class="demo-fill-btn xs-pressable" @click="fillDemo('admin')">
            管理员 13800138000
          </button>
          <button class="demo-fill-btn xs-pressable" @click="fillDemo('member')">
            家人 13900139000
          </button>
        </view>

        <button
          class="btn-outline quick-login-btn xs-pressable"
          :disabled="submitting"
          data-testid="quick-admin-login-btn"
          @click="quickAdminLogin"
        >
          ⚡ 一键体验管理员登录（免填图形码）
        </button>
      </view>

      <view class="disclaimer-wrap xs-fade-up" style="animation-delay: 160ms">
        <MedicalDisclaimer variant="compact" />
        <text class="disclaimer-detail-link" @click="showDisclaimerModal = true">
          查看完整《用药安全与免责声明》 ›
        </text>
      </view>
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
          输入注册手机号、绑定邮箱或账号，通过动态验证码重置密码
        </text>

        <view class="form-group">
          <text class="form-label">手机号 / 邮箱 / 账号</text>
          <view class="input-shell">
            <input
              v-model="resetForm.target"
              class="shell-input"
              type="text"
              placeholder="例如 13800138000"
            />
          </view>
        </view>

        <view class="form-group">
          <text class="form-label">6 位验证码</text>
          <view class="code-row">
            <view class="input-shell flex-1">
              <input
                v-model="resetForm.code"
                class="shell-input"
                type="text"
                maxlength="10"
                placeholder="输入 6 位验证码"
              />
            </view>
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
          <view class="input-shell">
            <input
              v-model="resetForm.newPassword"
              class="shell-input"
              type="password"
              password
              placeholder="请设置新密码（至少 6 位）"
            />
          </view>
        </view>

        <view class="form-group">
          <text class="form-label">确认新密码</text>
          <view class="input-shell">
            <input
              v-model="resetForm.confirmPassword"
              class="shell-input"
              type="password"
              password
              placeholder="请再次输入新密码"
              @confirm="submitResetPassword"
            />
          </view>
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
  padding-bottom: 32px;
}

.hero-header {
  position: relative;
  overflow: hidden;
  background: linear-gradient(150deg, #0A4D46 0%, #0F766E 62%, #199488 100%);
  padding: 24px 16px 46px;
  border-radius: 0 0 28px 28px;
  color: #FFFFFF;
}

.hero-glow {
  position: absolute;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.08);
  pointer-events: none;
}

.hero-glow-a {
  width: 150px;
  height: 150px;
  top: -48px;
  right: -36px;
}

.hero-glow-b {
  width: 110px;
  height: 110px;
  bottom: -36px;
  left: -26px;
}

.hero-brand-inner {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}

.hero-frame {
  width: 78px;
  height: 78px;
  border-radius: 24px;
  overflow: hidden;
  border: 2px solid rgba(255, 255, 255, 0.55);
  box-shadow: 0 10px 24px rgba(7, 50, 45, 0.28);
  margin-bottom: 10px;
}

.hero-img {
  width: 100%;
  height: 100%;
}

.brand-title {
  font-size: 22px;
  font-weight: 800;
  color: #FFFFFF;
  letter-spacing: 0.5px;
}

.brand-subtitle {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.86);
  margin-top: 3px;
}

.login-body {
  padding: 0 16px;
  margin-top: -28px;
  position: relative;
  z-index: 2;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.auth-card {
  padding: 16px;
  border-radius: 18px;
  box-shadow: 0 10px 28px rgba(17, 24, 22, 0.08);
}

.mode-tabs {
  display: flex;
  background-color: #E8F0ED;
  border-radius: 11px;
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
}

.mode-tab.is-active {
  background-color: #FFFFFF;
  color: var(--color-primary-dark);
  font-weight: 700;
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
  margin-bottom: 13px;
}

.label-between {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.form-label {
  display: block;
  font-size: 12px;
  font-weight: 700;
  color: var(--text-secondary);
  margin-bottom: 6px;
}

.form-tip {
  font-size: 11px;
  color: var(--color-primary);
  font-weight: 600;
}

.forgot-link {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary);
  cursor: pointer;
}

.input-shell {
  height: 42px;
  background-color: #F6F9F8;
  border: 1px solid #D9E5E0;
  border-radius: 11px;
  padding: 0 11px;
  display: flex;
  align-items: center;
  gap: 7px;
  box-sizing: border-box;
}

.input-icon {
  font-size: 13px;
  flex-shrink: 0;
}

.shell-input {
  flex: 1;
  min-width: 0;
  height: 40px;
  font-size: 14px;
  color: var(--text-main);
  background-color: transparent;
}

.captcha-text-input {
  letter-spacing: 2px;
  font-weight: 700;
  text-transform: uppercase;
}

.pwd-eye {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  padding: 3px 7px;
  border-radius: 6px;
  background-color: #E5F3EF;
  flex-shrink: 0;
  cursor: pointer;
}

.captcha-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.captcha-box {
  width: 122px;
  height: 42px;
  border-radius: 10px;
  border: 1px solid #C6DED6;
  background-color: #EDF7F4;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  position: relative;
  flex-shrink: 0;
  cursor: pointer;
}

.captcha-img {
  width: 120px;
  height: 40px;
  display: block;
}

.captcha-loading {
  font-size: 11px;
  color: var(--text-muted);
}

.captcha-refresh-tip {
  position: absolute;
  right: 3px;
  bottom: 1px;
  font-size: 8px;
  color: rgba(10, 77, 70, 0.72);
  background-color: rgba(255, 255, 255, 0.7);
  padding: 0 3px;
  border-radius: 4px;
  line-height: 1.2;
}

.code-row {
  display: flex;
  gap: 8px;
  align-items: center;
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
  height: 44px;
  line-height: 44px;
  font-size: 15px;
  margin-top: 4px;
}

.demo-card {
  background-color: #FBFDFC;
  padding: 13px 14px;
}

.demo-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 5px;
}

.demo-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.demo-tag {
  font-size: 10px;
  font-weight: 700;
  color: var(--color-primary);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
}

.demo-desc {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-bottom: 9px;
  line-height: 1.45;
}

.demo-btn-row {
  display: flex;
  gap: 8px;
  margin-bottom: 8px;
}

.demo-fill-btn {
  flex: 1;
  margin: 0;
  height: 34px;
  line-height: 32px;
  background-color: #FFFFFF;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-main);
  padding: 0 6px;
}

.quick-login-btn {
  width: 100%;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
  font-weight: 700;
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
  padding: 4px 0;
  cursor: pointer;
}

.modal-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1000;
  background-color: rgba(17, 24, 22, 0.56);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.modal-card {
  width: 100%;
  max-width: 420px;
  max-height: 85vh;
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

.modal-footer {
  display: flex;
  gap: 10px;
  margin-top: 6px;
}

.modal-btn {
  flex: 1;
}

.disclaimer-extra {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.disclaimer-item {
  font-size: 12px;
  line-height: 1.55;
  color: var(--text-secondary);
}
</style>
