<script setup lang="ts">
defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

withDefaults(
  defineProps<{
    isEmptyCabinet?: boolean;
  }>(),
  {
    isEmptyCabinet: false,
  },
);

const emit = defineEmits<{
  (e: "scan"): void;
  (e: "guide"): void;
  (e: "family"): void;
  (e: "dismiss"): void;
}>();
</script>

<template>
  <view class="card guide-card xs-fade-up">
    <view class="guide-head">
      <view class="guide-title-wrap">
        <text class="guide-badge">新手上手</text>
        <text class="guide-title">
          {{ isEmptyCabinet ? "3 步开启全家智能药箱" : "3 步轻松上手箱守药箱" }}
        </text>
      </view>
      <text class="guide-dismiss" @click="emit('dismiss')">收起引导</text>
    </view>

    <view class="guide-steps">
      <view class="guide-step xs-pressable" @click="emit('scan')">
        <view class="step-num"><text>1</text></view>
        <view class="step-body">
          <text class="step-name">拍一拍药盒建档</text>
          <text class="step-desc">自动识别药名、效期与存放位置，少打字不出错</text>
        </view>
        <text class="step-action">去拍照 ›</text>
      </view>

      <view class="guide-step xs-pressable" @click="emit('guide')">
        <view class="step-num step-num-amber"><text>2</text></view>
        <view class="step-body">
          <text class="step-name">看懂三色效期灯</text>
          <text class="step-desc">绿=放心用 · 黄=90天内临期 · 红=30天内紧急/已过期</text>
        </view>
        <text class="step-action">看科普 ›</text>
      </view>

      <view class="guide-step xs-pressable" @click="emit('family')">
        <view class="step-num step-num-dark"><text>3</text></view>
        <view class="step-body">
          <text class="step-name">邀请家人共用 + 用药打卡</text>
          <text class="step-desc">分享 6 位家庭码同步库存，每天打卡自动扣余量</text>
        </view>
        <text class="step-action">家庭码 ›</text>
      </view>
    </view>
  </view>
</template>

<style scoped>
.guide-card {
  margin-bottom: 10px;
  border: 1px solid #C6E2DA;
  background: linear-gradient(135deg, #F3FBF9 0%, #FFFFFF 100%);
}

.guide-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.guide-title-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
}

.guide-badge {
  font-size: 10px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: var(--color-primary);
  padding: 2px 7px;
  border-radius: 999px;
}

.guide-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.guide-dismiss {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
  padding: 2px 6px;
  cursor: pointer;
}

.guide-steps {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.guide-step {
  display: flex;
  align-items: center;
  gap: 10px;
  background-color: #FFFFFF;
  border: 1px solid #E1ECE8;
  border-radius: 10px;
  padding: 8px 10px;
  cursor: pointer;
}

.step-num {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background-color: var(--color-primary);
  color: #FFFFFF;
  font-size: 12px;
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.step-num-amber {
  background-color: var(--status-warning);
}

.step-num-dark {
  background-color: var(--color-primary-dark);
}

.step-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.step-name {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.step-desc {
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.4;
}

.step-action {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}
</style>
