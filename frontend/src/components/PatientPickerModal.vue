<script setup lang="ts">
import type { HealthProfileOut } from "@/api/types";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const props = withDefaults(
  defineProps<{
    visible: boolean;
    profiles: HealthProfileOut[];
    modelValue: number | null;
    allowFamilyAll?: boolean;
    title?: string;
    subtitle?: string;
  }>(),
  {
    allowFamilyAll: true,
    title: "选择当前关注用药人",
    subtitle: "AI 问答与安全核查将自动联动该成员的过敏史、慢病与人群禁忌",
  },
);

const emit = defineEmits<{
  "update:visible": [val: boolean];
  "update:modelValue": [val: number | null];
}>();

function close(): void {
  emit("update:visible", false);
}

function selectPatient(id: number | null): void {
  emit("update:modelValue", id);
  close();
}

function avatarInitial(name: string): string {
  const clean = (name || "").trim();
  return clean ? clean.slice(0, 1) : "家";
}
</script>

<template>
  <view v-if="visible" class="sheet-mask xs-mask-in" @click="close">
    <view class="sheet-card xs-pop-in" @click.stop>
      <view class="sheet-head">
        <view>
          <text class="sheet-title">{{ title }}</text>
          <text class="sheet-sub">{{ subtitle }}</text>
        </view>
        <text class="sheet-close" @click="close">关闭</text>
      </view>

      <scroll-view scroll-y class="sheet-scroll">
        <view class="patient-opt-list">
          <view
            v-if="allowFamilyAll"
            class="patient-opt-row"
            :class="{ 'is-selected': modelValue === null }"
            data-testid="patient-opt-all"
            @click="selectPatient(null)"
          >
            <view class="opt-avatar opt-avatar-family">
              <text class="opt-avatar-text">全</text>
            </view>
            <view class="opt-body">
              <view class="opt-title-row">
                <text class="opt-name">全家通用</text>
                <text class="opt-age-tag">不限定个人档案</text>
              </view>
              <text class="opt-desc">按家庭整体库存与成人/通用安全规则解答</text>
            </view>
            <view class="radio-circle" :class="{ 'is-checked': modelValue === null }">
              <view v-if="modelValue === null" class="radio-dot" />
            </view>
          </view>

          <view
            v-for="hp in profiles"
            :key="hp.id"
            class="patient-opt-row"
            :class="{ 'is-selected': modelValue === hp.id }"
            :data-testid="`patient-opt-${hp.id}`"
            @click="selectPatient(hp.id)"
          >
            <view class="opt-avatar">
              <text class="opt-avatar-text">{{ avatarInitial(hp.name) }}</text>
            </view>
            <view class="opt-body">
              <view class="opt-title-row">
                <text class="opt-name">{{ hp.name }}</text>
                <text class="opt-rel-tag">{{ hp.relation }}</text>
                <text class="opt-age-tag">{{ hp.age_group }}</text>
              </view>

              <view
                v-if="hp.allergies.length > 0 || hp.chronic_conditions.length > 0 || hp.special_status"
                class="opt-flags"
              >
                <text v-if="hp.allergies.length > 0" class="flag-allergy">
                  ⚠ 过敏：{{ hp.allergies.join("、") }}
                </text>
                <text v-if="hp.chronic_conditions.length > 0" class="flag-chronic">
                  慢病：{{ hp.chronic_conditions.join("、") }}
                </text>
                <text v-if="hp.special_status" class="flag-chronic">
                  {{ hp.special_status }}
                </text>
              </view>
              <text v-else class="opt-desc">无已知药物过敏史或特殊禁忌记录</text>
            </view>

            <view class="radio-circle" :class="{ 'is-checked': modelValue === hp.id }">
              <view v-if="modelValue === hp.id" class="radio-dot" />
            </view>
          </view>
        </view>
      </scroll-view>
    </view>
  </view>
</template>

<style scoped>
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
  color: var(--text-main, #111816);
}

.sheet-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary, #51635C);
  margin-top: 2px;
}

.sheet-close {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary, #51635C);
  padding: 4px 8px;
  flex-shrink: 0;
  cursor: pointer;
}

.sheet-scroll {
  max-height: 56vh;
}

.patient-opt-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.patient-opt-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 12px;
  border-radius: 12px;
  border: 1px solid #DFEAE5;
  background-color: #F9FBFA;
  cursor: pointer;
}

.patient-opt-row.is-selected {
  border-color: var(--color-primary, #0F766E);
  background-color: #EDF8F5;
}

.opt-avatar {
  width: 38px;
  height: 38px;
  border-radius: 999px;
  background-color: #0F766E;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.opt-avatar-family {
  background-color: #2E6F95;
}

.opt-avatar-text {
  font-size: 15px;
  font-weight: 700;
  color: #FFFFFF;
}

.opt-body {
  flex: 1;
  min-width: 0;
}

.opt-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.opt-name {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.opt-rel-tag,
.opt-age-tag {
  font-size: 10px;
  font-weight: 600;
  color: var(--text-secondary, #3C4D47);
  background-color: #E7F0ED;
  padding: 1px 6px;
  border-radius: 999px;
}

.opt-flags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 4px;
}

.flag-allergy {
  font-size: 11px;
  font-weight: 700;
  color: #B91C1C;
  background-color: #FDECEC;
  padding: 2px 7px;
  border-radius: 6px;
}

.flag-chronic {
  font-size: 11px;
  font-weight: 600;
  color: #B45309;
  background-color: #FEF3C7;
  padding: 2px 7px;
  border-radius: 6px;
}

.opt-desc {
  display: block;
  font-size: 11px;
  color: var(--text-muted, #6B7B75);
  margin-top: 3px;
}

.radio-circle {
  width: 20px;
  height: 20px;
  border-radius: 999px;
  border: 1.5px solid #B5C7C1;
  background-color: #FFFFFF;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.radio-circle.is-checked {
  border-color: var(--color-primary, #0F766E);
}

.radio-dot {
  width: 10px;
  height: 10px;
  border-radius: 999px;
  background-color: var(--color-primary, #0F766E);
}
</style>
