<script setup lang="ts">
import { useRecognizeStore } from "@/stores/recognize";
import { SAFETY_GUIDES } from "@/utils/safetyGuides";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const recognizeStore = useRecognizeStore();
</script>

<template>
  <view
    v-if="recognizeStore.safetyGuideOpen"
    class="guide-mask xs-mask-in"
    @click="recognizeStore.closeSafetyGuide()"
  >
    <view class="guide-sheet xs-sheet-up" @click.stop>
      <view class="sheet-handle" />
      <view class="guide-header">
        <view class="guide-title-wrap">
          <image src="/static/icons/act-guide.png" class="guide-icon" mode="aspectFit" />
          <view>
            <text class="guide-title">家庭安全用药小百科</text>
            <text class="guide-sub">箱守核心效期算法与安全用药准则</text>
          </view>
        </view>
      </view>

      <scroll-view class="guide-scroll" scroll-y :show-scrollbar="false">
        <view class="guide-list">
          <view
            v-for="item in SAFETY_GUIDES"
            :key="item.id"
            class="guide-card"
            :class="`tone-${item.tone}`"
          >
            <view class="guide-card-top">
              <text class="guide-tag" :class="`tag-${item.tone}`">{{ item.tag }}</text>
            </view>
            <text class="guide-card-title">{{ item.title }}</text>
            <view class="rule-pill">
              <text class="rule-text">{{ item.rule }}</text>
            </view>
            <text class="guide-card-desc">{{ item.detail }}</text>
          </view>
        </view>
      </scroll-view>

      <button
        class="btn-primary guide-close-btn xs-pressable"
        @click="recognizeStore.closeSafetyGuide()"
      >
        我知道了
      </button>
    </view>
  </view>
</template>

<style scoped>
.guide-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 96;
  background-color: rgba(17, 24, 22, 0.5);
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.guide-sheet {
  width: 100%;
  max-width: min(var(--app-max-width, 520px), 620px);
  max-height: 82vh;
  background-color: #FFFFFF;
  border-radius: 20px 20px 0 0;
  padding: 10px 16px calc(16px + env(safe-area-inset-bottom));
  display: flex;
  flex-direction: column;
  box-shadow: 0 -8px 28px rgba(17, 24, 22, 0.16);
}

.sheet-handle {
  width: 38px;
  height: 4px;
  border-radius: 999px;
  background-color: #D2DDD8;
  margin: 0 auto 12px;
}

.guide-header {
  margin-bottom: 12px;
}

.guide-title-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
}

.guide-icon {
  width: 32px;
  height: 32px;
  flex-shrink: 0;
}

.guide-title {
  display: block;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-main);
}

.guide-sub {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
}

.guide-scroll {
  max-height: 56vh;
  margin-bottom: 12px;
}

.guide-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.guide-card {
  background-color: #F8FAF9;
  border: 1px solid var(--border-line);
  border-left-width: 4px;
  border-radius: 12px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tone-teal {
  border-left-color: var(--color-primary);
}

.tone-amber {
  border-left-color: var(--status-warning);
}

.tone-crimson {
  border-left-color: var(--status-urgent);
}

.guide-card-top {
  display: flex;
}

.guide-tag {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}

.tag-teal {
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
}

.tag-amber {
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
}

.tag-crimson {
  color: var(--status-urgent);
  background-color: var(--status-urgent-bg);
}

.guide-card-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.rule-pill {
  background-color: #FFFFFF;
  border: 1px solid #E1EAE6;
  border-radius: 8px;
  padding: 6px 9px;
}

.rule-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary-dark);
}

.guide-card-desc {
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.55;
}

.guide-close-btn {
  width: 100%;
}
</style>
