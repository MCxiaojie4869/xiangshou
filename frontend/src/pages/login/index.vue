<script setup lang="ts">
import { ref } from "vue";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();

const mode = ref<"login" | "register">("login");
const username = ref("");
const nickname = ref("");
const password = ref("");
const submitting = ref(false);

function switchMode(nextMode: "login" | "register"): void {
  mode.value = nextMode;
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

async function handleSubmit(): Promise<void> {
  const cleanUsername = username.value.trim();
  const cleanNickname = nickname.value.trim();

  if (!cleanUsername) {
    uni.showToast({ title: "请输入用户名", icon: "none" });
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
          <text>账号登录</text>
        </view>
        <view
          class="mode-tab"
          :class="{ 'is-active': mode === 'register' }"
          @click="switchMode('register')"
        >
          <text>新用户注册</text>
        </view>
      </view>

      <view class="form-group">
        <text class="form-label">用户名</text>
        <input
          v-model="username"
          class="form-input"
          type="text"
          :placeholder="mode === 'register' ? '请输入用户名（至少3位）' : '请输入用户名'"
          confirm-type="next"
        />
      </view>

      <view v-if="mode === 'register'" class="form-group">
        <text class="form-label">家庭昵称（选填）</text>
        <input
          v-model="nickname"
          class="form-input"
          type="text"
          placeholder="如：爸爸、妈妈、张医生"
          confirm-type="next"
        />
      </view>

      <view class="form-group">
        <text class="form-label">密码</text>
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

      <button
        class="btn-primary submit-btn xs-pressable"
        :disabled="submitting"
        @click="handleSubmit"
      >
        {{ submitting ? "处理中..." : mode === "login" ? "登录药箱" : "注册并创建家庭药箱" }}
      </button>
    </view>

    <view class="card demo-card xs-fade-up" style="animation-delay: 150ms">
      <view class="demo-header">
        <text class="demo-title">答辩演示快捷入口</text>
        <text class="demo-tag">Demo</text>
      </view>
      <text class="demo-desc">
        预置 18 种常见家庭药品、150 条标准药库及开封折算数据（邀请码 XS2026）：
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
}

.mode-tab {
  flex: 1;
  height: 36px;
  line-height: 36px;
  text-align: center;
  border-radius: 8px;
  font-size: 14px;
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

.form-group {
  margin-bottom: 14px;
}

.form-label {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 6px;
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
</style>
