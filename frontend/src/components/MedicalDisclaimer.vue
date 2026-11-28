<script setup lang="ts">
import { ref } from "vue";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

withDefaults(
  defineProps<{
    variant?: "compact" | "card" | "banner" | "leaflet";
  }>(),
  {
    variant: "compact",
  },
);

const bannerExpanded = ref(false);
</script>

<template>
  <view
    v-if="variant === 'banner'"
    class="disclaimer-box is-banner"
    data-testid="disclaimer-banner"
    @click="bannerExpanded = !bannerExpanded"
  >
    <view class="banner-top-row">
      <view class="banner-left">
        <text class="disclaimer-badge">医疗安全提示</text>
        <text class="banner-summary">AI 辅助信息仅供参考，不替代医生诊断</text>
      </view>
      <text class="banner-toggle">{{ bannerExpanded ? "收起 ▴" : "查看详情 ▾" }}</text>
    </view>
    <text v-if="bannerExpanded" class="banner-detail">
      箱守（XiangShou）提供的药品分类索引、效期预警及 AI 辅助识别/分析信息均仅供参考，不构成临床医疗诊断、处方或用药建议。请严格遵照原版药品说明书及执业医师、药师指导用药；如出现身体不适、高热不退或症状持续加重，请立即前往正规医疗机构就诊。
    </text>
  </view>

  <view
    v-else-if="variant === 'leaflet'"
    class="disclaimer-box is-leaflet"
    data-testid="leaflet-disclaimer"
  >
    <view class="disclaimer-head">
      <text class="leaflet-warn-badge">说明书辅助阅读提醒</text>
      <text class="leaflet-warn-title">请务必核对原版纸质说明书</text>
    </view>
    <text class="disclaimer-text is-leaflet-text">
      本功能仅基于 AI 对药品说明书进行大白话大概信息提炼以辅助阅读，可能存在识别误差或细节省略，不能替代原版说明书。实际用法用量、禁忌人群及不良反应请一切以药品包装内原版说明书本身及执业医师、药师指导为准。
    </text>
  </view>

  <view v-else class="disclaimer-box" :class="`is-${variant}`">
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

.disclaimer-box.is-banner {
  background-color: #FFFBF2;
  border: 1px solid #F2D3A0;
  padding: 8px 12px;
  cursor: pointer;
}

.banner-top-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.banner-left {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1;
  min-width: 0;
}

.banner-summary {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary, #3C4D47);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.banner-toggle {
  font-size: 11px;
  font-weight: 700;
  color: var(--status-warning, #B45309);
  flex-shrink: 0;
}

.banner-detail {
  display: block;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed #EBD2A4;
  font-size: 12px;
  line-height: 1.55;
  color: var(--text-secondary, #3C4D47);
}

.disclaimer-box.is-leaflet {
  background-color: #FFF8EC;
  border: 1px solid #F2C98A;
  border-left: 4px solid #D97706;
  padding: 10px 12px;
  margin-top: 10px;
}

.leaflet-warn-badge {
  font-size: 10px;
  font-weight: 700;
  color: #9A3412;
  background-color: #FED7AA;
  padding: 2px 7px;
  border-radius: 999px;
}

.leaflet-warn-title {
  font-size: 12px;
  font-weight: 700;
  color: #7C2D12;
}

.is-leaflet-text {
  color: #5C3A21;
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
  flex-shrink: 0;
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
