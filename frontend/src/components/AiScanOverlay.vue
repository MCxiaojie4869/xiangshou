<script setup lang="ts">
import { computed } from "vue";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const props = withDefaults(
  defineProps<{
    visible: boolean;
    previewImage?: string;
    imageCount?: number;
    modeLabel?: string;
    title?: string;
    elapsedSeconds?: number;
    activeStage?: number;
    steps?: string[];
    reassureText?: string;
  }>(),
  {
    previewImage: "",
    imageCount: 1,
    modeLabel: "",
    title: "AI 正在扫描分析药盒…",
    elapsedSeconds: 0,
    activeStage: 0,
    steps: undefined,
    reassureText: "",
  },
);

const DEFAULT_PIPELINE_STEPS = [
  "视觉提取药盒多面文字",
  "核对 1,020 条本地标准药库",
  "DeepSeek 防幻觉效期校验",
];

const displaySteps = computed(() =>
  props.steps && props.steps.length > 0 ? props.steps : DEFAULT_PIPELINE_STEPS,
);

const displayReassure = computed(
  () => props.reassureText || "多面信息分析通常需 3～10 秒，请勿关闭页面",
);
</script>

<template>
  <view v-if="visible" class="scan-overlay-mask xs-mask-in">
    <view class="scan-overlay-card xs-pop-in">
      <!-- 药盒激光扫描取景框 -->
      <view class="scan-viewport">
        <image
          v-if="previewImage"
          :src="previewImage"
          mode="aspectFit"
          class="scan-photo"
        />
        <view v-else class="scan-placeholder">
          <image
            src="/static/icons/act-camera.png"
            mode="aspectFit"
            class="scan-placeholder-icon"
          />
          <text class="scan-placeholder-text">AI 智能识药盒</text>
        </view>

        <!-- 四角高亮取景框线 -->
        <view class="corner corner-tl" />
        <view class="corner corner-tr" />
        <view class="corner corner-bl" />
        <view class="corner corner-br" />

        <!-- 多图与模式浮标 -->
        <view v-if="imageCount > 1" class="multi-badge">
          <text class="multi-badge-text">共 {{ imageCount }} 张联合识别</text>
        </view>
        <view v-if="modeLabel" class="mode-badge">
          <text class="mode-badge-text">{{ modeLabel }}</text>
        </view>

        <!-- 循环激光扫描光束 -->
        <view class="scan-beam-track">
          <view class="scan-beam-wrap">
            <view class="scan-beam-glow" />
            <view class="scan-beam-line" />
          </view>
        </view>
      </view>

      <!-- 状态标题与秒数计时 -->
      <view class="scan-status-row">
        <view class="scan-spinner-row">
          <view class="scan-spinner" />
          <text class="scan-title">{{ title }}</text>
        </view>
        <text class="scan-timer">{{ elapsedSeconds }}s</text>
      </view>

      <!-- 流水线 3 步实时进度 -->
      <view class="pipeline-list">
        <view
          v-for="(label, idx) in displaySteps"
          :key="label"
          class="pipeline-item"
          :class="{
            'is-done': idx < activeStage,
            'is-active': idx === activeStage,
          }"
        >
          <view class="step-indicator">
            <text v-if="idx < activeStage" class="step-check">✓</text>
            <view v-else-if="idx === activeStage" class="step-dot-pulse" />
            <view v-else class="step-dot-idle" />
          </view>
          <text class="pipeline-label">{{ label }}</text>
        </view>
      </view>

      <text class="scan-reassure">
        {{ displayReassure }}
      </text>
    </view>
  </view>
</template>

<style scoped>
.scan-overlay-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1200;
  background-color: rgba(12, 24, 22, 0.72);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.scan-overlay-card {
  width: 100%;
  max-width: 344px;
  background-color: #FFFFFF;
  border-radius: 18px;
  padding: 18px;
  box-shadow: 0 18px 42px rgba(10, 26, 23, 0.34);
}

.scan-viewport {
  position: relative;
  width: 100%;
  height: 176px;
  border-radius: 12px;
  background-color: #0D2320;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 14px;
}

.scan-photo {
  width: 100%;
  height: 100%;
  display: block;
  opacity: 0.92;
}

.scan-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.scan-placeholder-icon {
  width: 42px;
  height: 42px;
  opacity: 0.9;
}

.scan-placeholder-text {
  font-size: 13px;
  font-weight: 600;
  color: #A7DBD4;
}

.corner {
  position: absolute;
  width: 18px;
  height: 18px;
  z-index: 3;
}

.corner-tl {
  top: 10px;
  left: 10px;
  border-top: 3px solid #2DD4BF;
  border-left: 3px solid #2DD4BF;
  border-top-left-radius: 4px;
}

.corner-tr {
  top: 10px;
  right: 10px;
  border-top: 3px solid #2DD4BF;
  border-right: 3px solid #2DD4BF;
  border-top-right-radius: 4px;
}

.corner-bl {
  bottom: 10px;
  left: 10px;
  border-bottom: 3px solid #2DD4BF;
  border-left: 3px solid #2DD4BF;
  border-bottom-left-radius: 4px;
}

.corner-br {
  bottom: 10px;
  right: 10px;
  border-bottom: 3px solid #2DD4BF;
  border-right: 3px solid #2DD4BF;
  border-bottom-right-radius: 4px;
}

.multi-badge {
  position: absolute;
  top: 10px;
  right: 10px;
  z-index: 4;
  background-color: rgba(13, 122, 111, 0.88);
  border: 1px solid rgba(45, 212, 191, 0.55);
  border-radius: 999px;
  padding: 2px 9px;
}

.multi-badge-text {
  font-size: 11px;
  font-weight: 700;
  color: #FFFFFF;
}

.mode-badge {
  position: absolute;
  bottom: 10px;
  left: 10px;
  z-index: 4;
  background-color: rgba(12, 24, 22, 0.72);
  border-radius: 999px;
  padding: 2px 8px;
}

.mode-badge-text {
  font-size: 10px;
  font-weight: 600;
  color: #B9ECE5;
}

.scan-beam-track {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 2;
  pointer-events: none;
}

@keyframes xsLaserSweep {
  0% {
    transform: translateY(-10px);
  }
  50% {
    transform: translateY(144px);
  }
  100% {
    transform: translateY(-10px);
  }
}

.scan-beam-wrap {
  width: 100%;
  display: flex;
  flex-direction: column;
  animation: xsLaserSweep 2.1s ease-in-out infinite;
}

.scan-beam-glow {
  width: 100%;
  height: 30px;
  background: linear-gradient(
    to bottom,
    rgba(45, 212, 191, 0),
    rgba(45, 212, 191, 0.34)
  );
}

.scan-beam-line {
  width: 100%;
  height: 3px;
  background-color: #2DD4BF;
  box-shadow: 0 0 12px 2px rgba(45, 212, 191, 0.85);
}

.scan-status-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 12px;
}

.scan-spinner-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex: 1;
}

@keyframes xsSpin {
  0% {
    transform: rotate(0deg);
  }
  100% {
    transform: rotate(360deg);
  }
}

.scan-spinner {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 2.5px solid #D4EBE7;
  border-top-color: var(--color-primary);
  flex-shrink: 0;
  animation: xsSpin 0.85s linear infinite;
}

.scan-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.scan-timer {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
  flex-shrink: 0;
}

.pipeline-list {
  background-color: #F6FAF8;
  border: 1px solid #DFECE7;
  border-radius: 10px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 10px;
}

.pipeline-item {
  display: flex;
  align-items: center;
  gap: 8px;
}

.step-indicator {
  width: 18px;
  height: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.step-check {
  font-size: 13px;
  font-weight: 800;
  color: var(--color-primary);
}

@keyframes xsPulseDot {
  0%,
  100% {
    transform: scale(1);
    opacity: 1;
  }
  50% {
    transform: scale(1.35);
    opacity: 0.55;
  }
}

.step-dot-pulse {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background-color: var(--color-primary);
  animation: xsPulseDot 1.1s ease-in-out infinite;
}

.step-dot-idle {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background-color: #C7D6D1;
}

.pipeline-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
}

.pipeline-item.is-done .pipeline-label {
  color: var(--color-primary-dark);
}

.pipeline-item.is-active .pipeline-label {
  color: var(--text-main);
  font-weight: 700;
}

.scan-reassure {
  display: block;
  text-align: center;
  font-size: 11px;
  color: var(--text-muted);
}
</style>
