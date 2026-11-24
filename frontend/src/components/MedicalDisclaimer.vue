<script setup lang="ts">
defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

withDefaults(
  defineProps<{
    variant?: "compact" | "card";
  }>(),
  {
    variant: "compact",
  },
);
</script>

<template>
  <view class="disclaimer-box" :class="`is-${variant}`">
    <view v-if="variant === 'card'" class="disclaimer-head">
      <text class="disclaimer-badge">医疗安全提示</text>
      <text class="disclaimer-title">用药安全与免责声明</text>
    </view>
    <text class="disclaimer-text">
      {{
        variant === "card"
          ? "箱守（XiangShou）提供的药品分类索引、效期预警及 AI 辅助识别/分析信息均仅供参考，不构成临床医疗诊断、处方或用药建议。请严格遵照药品说明书及执业医师、药师指导用药；如出现身体不适、高热不退或症状持续加重，请立即前往正规医疗机构就诊。"
          : "免责声明：箱守展示信息及 AI 分析仅供参考，不替代医生诊断；身体不适请立即就医。"
      }}
    </text>
  </view>
</template>

<style scoped>
.disclaimer-box {
  border-radius: 10px;
  box-sizing: border-box;
}

.disclaimer-box.is-compact {
  background-color: #F4F7F6;
  border: 1px solid #DFEAE5;
  padding: 8px 12px;
  margin-top: 12px;
}

.disclaimer-box.is-card {
  background-color: #FFFBF2;
  border: 1px solid #F2D3A0;
  padding: 12px 14px;
}

.disclaimer-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.disclaimer-badge {
  font-size: 10px;
  font-weight: 700;
  color: var(--status-warning, #B45309);
  background-color: var(--status-warning-bg, #FEF3C7);
  padding: 2px 7px;
  border-radius: 999px;
}

.disclaimer-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main, #111816);
}

.disclaimer-text {
  display: block;
  font-size: 11px;
  line-height: 1.55;
  color: var(--text-secondary, #3C4D47);
}

.disclaimer-box.is-card .disclaimer-text {
  font-size: 12px;
}
</style>
