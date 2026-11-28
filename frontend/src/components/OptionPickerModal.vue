<script setup lang="ts">
import { ref, watch } from "vue";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

export interface PickerOptionItem {
  value: string;
  label?: string;
  icon?: string;
  badge?: string;
  desc?: string;
}

const props = withDefaults(
  defineProps<{
    visible: boolean;
    title: string;
    subtitle?: string;
    modelValue: string;
    options: PickerOptionItem[];
    allowCustom?: boolean;
    customPlaceholder?: string;
    layout?: "list" | "grid";
    emptyText?: string;
    customHintText?: string;
    customButtonText?: string;
  }>(),
  {
    subtitle: "",
    allowCustom: true,
    customPlaceholder: "输入自定义内容...",
    layout: "list",
    emptyText: "",
    customHintText: "",
    customButtonText: "确定",
  },
);

const emit = defineEmits<{
  "update:visible": [val: boolean];
  "update:modelValue": [val: string];
}>();

const customInput = ref("");

watch(
  () => props.visible,
  (isVisible) => {
    if (isVisible) {
      customInput.value = "";
    }
  },
);

function close(): void {
  emit("update:visible", false);
}

function selectOption(val: string): void {
  emit("update:modelValue", val);
  close();
}

function submitCustom(): void {
  const clean = customInput.value.trim();
  if (!clean) {
    uni.showToast({ title: "请输入自定义内容", icon: "none" });
    return;
  }
  emit("update:modelValue", clean);
  close();
}
</script>

<template>
  <view v-if="visible" class="op-mask xs-mask-in" @click="close">
    <view class="op-sheet xs-pop-in" @click.stop>
      <view class="op-head">
        <view class="op-head-left">
          <text class="op-title">{{ title }}</text>
          <text v-if="subtitle" class="op-sub">{{ subtitle }}</text>
        </view>
        <text class="op-close" @click="close">关闭</text>
      </view>

      <view v-if="options.length === 0 && emptyText" class="op-empty-box">
        <text class="op-empty-text">{{ emptyText }}</text>
      </view>

      <scroll-view v-else scroll-y class="op-scroll">
        <view v-if="layout === 'grid'" class="op-grid">
          <view
            v-for="opt in options"
            :key="opt.value"
            class="op-grid-item"
            :class="{ 'is-selected': modelValue === opt.value }"
            :data-testid="`opt-item-${opt.value}`"
            @click="selectOption(opt.value)"
          >
            <image
              v-if="opt.icon"
              :src="opt.icon"
              mode="aspectFit"
              class="op-grid-icon"
            />
            <text class="op-grid-label">{{ opt.label || opt.value }}</text>
          </view>
        </view>

        <view v-else class="op-list">
          <view
            v-for="opt in options"
            :key="opt.value"
            class="op-list-item"
            :class="{ 'is-selected': modelValue === opt.value }"
            :data-testid="`opt-item-${opt.value}`"
            @click="selectOption(opt.value)"
          >
            <image
              v-if="opt.icon"
              :src="opt.icon"
              mode="aspectFit"
              class="op-list-icon"
            />
            <view class="op-list-body">
              <view class="op-list-title-row">
                <text class="op-list-label">{{ opt.label || opt.value }}</text>
                <text v-if="opt.badge" class="op-list-badge">{{ opt.badge }}</text>
              </view>
              <text v-if="opt.desc" class="op-list-desc">{{ opt.desc }}</text>
            </view>
            <view class="op-radio" :class="{ 'is-checked': modelValue === opt.value }">
              <view v-if="modelValue === opt.value" class="op-radio-dot" />
            </view>
          </view>
        </view>
      </scroll-view>

      <view v-if="allowCustom" class="op-custom-section">
        <view class="op-custom-bar">
          <input
            v-model="customInput"
            class="op-custom-input"
            type="text"
            maxlength="50"
            :placeholder="customPlaceholder"
            @confirm="submitCustom"
          />
          <button
            class="btn-primary op-custom-btn xs-pressable"
            data-testid="opt-custom-confirm"
            @click="submitCustom"
          >
            {{ customButtonText }}
          </button>
        </view>
        <text v-if="customHintText" class="op-custom-hint">{{ customHintText }}</text>
      </view>
    </view>
  </view>
</template>

<style scoped>
.op-mask {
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

.op-sheet {
  width: 100%;
  max-width: 540px;
  margin: 0 auto;
  background-color: #FFFFFF;
  border-radius: 18px 18px 0 0;
  padding: 16px 16px 18px;
  box-sizing: border-box;
  box-shadow: 0 -8px 28px rgba(17, 24, 22, 0.16);
}

.op-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.op-head-left {
  flex: 1;
  min-width: 0;
}

.op-title {
  display: block;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.op-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary, #51635C);
  margin-top: 2px;
}

.op-close {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary, #51635C);
  padding: 4px 8px;
  flex-shrink: 0;
  cursor: pointer;
}

.op-scroll {
  max-height: 46vh;
}

.op-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  padding-bottom: 4px;
}

.op-grid-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 11px 12px;
  border-radius: 11px;
  border: 1px solid #DFEAE5;
  background-color: #F8FBFA;
  cursor: pointer;
}

.op-grid-item.is-selected {
  border-color: var(--color-primary, #0F766E);
  background-color: #EBF7F4;
}

.op-grid-icon {
  width: 22px;
  height: 22px;
  flex-shrink: 0;
}

.op-grid-label {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.op-grid-item.is-selected .op-grid-label {
  color: var(--color-primary-dark, #0A4D46);
}

.op-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding-bottom: 4px;
}

.op-list-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 12px;
  border-radius: 11px;
  border: 1px solid #DFEAE5;
  background-color: #F8FBFA;
  cursor: pointer;
}

.op-list-item.is-selected {
  border-color: var(--color-primary, #0F766E);
  background-color: #EBF7F4;
}

.op-list-icon {
  width: 22px;
  height: 22px;
  flex-shrink: 0;
}

.op-list-body {
  flex: 1;
  min-width: 0;
}

.op-list-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.op-list-label {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.op-list-badge {
  font-size: 10px;
  font-weight: 700;
  color: #0F766E;
  background-color: #DDF3EE;
  padding: 1px 6px;
  border-radius: 999px;
}

.op-list-desc {
  display: block;
  font-size: 11px;
  color: var(--text-secondary, #51635C);
  margin-top: 2px;
}

.op-radio {
  width: 19px;
  height: 19px;
  border-radius: 999px;
  border: 1.5px solid #B5C7C1;
  background-color: #FFFFFF;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.op-radio.is-checked {
  border-color: var(--color-primary, #0F766E);
}

.op-radio-dot {
  width: 9px;
  height: 9px;
  border-radius: 999px;
  background-color: var(--color-primary, #0F766E);
}

.op-empty-box {
  background-color: #F6F9F8;
  border: 1px dashed #CBD9D4;
  border-radius: 12px;
  padding: 20px 14px;
  text-align: center;
}

.op-empty-text {
  font-size: 13px;
  color: var(--text-secondary, #51635C);
  line-height: 1.5;
}

.op-custom-section {
  padding-top: 12px;
  margin-top: 10px;
  border-top: 1px solid #E8F0ED;
}

.op-custom-bar {
  display: flex;
  align-items: center;
  gap: 8px;
}

.op-custom-input {
  flex: 1;
  height: 38px;
  background-color: #F4F7F6;
  border: 1px solid #D5E2DD;
  border-radius: 9px;
  padding: 0 10px;
  font-size: 13px;
  color: var(--text-main, #111816);
}

.op-custom-btn {
  height: 38px;
  line-height: 38px;
  font-size: 13px;
  padding: 0 16px;
  flex-shrink: 0;
}

.op-custom-hint {
  display: block;
  font-size: 11px;
  color: #8A9A94;
  margin-top: 6px;
  line-height: 1.45;
}
</style>
