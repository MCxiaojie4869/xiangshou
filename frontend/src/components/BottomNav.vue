<script setup lang="ts">
import IntakeActionSheet from "@/components/IntakeActionSheet.vue";
import { useRecognizeStore } from "@/stores/recognize";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

export type NavKey = "home" | "restock" | "logs" | "family";

const props = withDefaults(
  defineProps<{
    active: NavKey;
    restockCount?: number;
  }>(),
  {
    restockCount: 0,
  },
);

const recognizeStore = useRecognizeStore();

interface NavItem {
  key: NavKey;
  label: string;
  icon: string;
  activeIcon: string;
  url: string;
}

const leftTabs: NavItem[] = [
  {
    key: "home",
    label: "药箱",
    icon: "/static/icons/tab-home.png",
    activeIcon: "/static/icons/tab-home-active.png",
    url: "/pages/home/index",
  },
  {
    key: "restock",
    label: "补货",
    icon: "/static/icons/tab-restock.png",
    activeIcon: "/static/icons/tab-restock-active.png",
    url: "/pages/restock/index",
  },
];

const rightTabs: NavItem[] = [
  {
    key: "logs",
    label: "流水",
    icon: "/static/icons/tab-logs.png",
    activeIcon: "/static/icons/tab-logs-active.png",
    url: "/pages/logs/index",
  },
  {
    key: "family",
    label: "家庭",
    icon: "/static/icons/tab-family.png",
    activeIcon: "/static/icons/tab-family-active.png",
    url: "/pages/family/index",
  },
];

function goTab(item: NavItem): void {
  if (item.key === props.active) return;
  uni.reLaunch({ url: item.url });
}

function handleFabClick(): void {
  recognizeStore.toggleIntakeSheet();
}
</script>

<template>
  <view class="bottom-nav">
    <view class="bottom-nav-inner">
      <view
        v-for="item in leftTabs"
        :key="item.key"
        class="nav-item xs-pressable"
        :class="{ 'is-active': item.key === active }"
        @click="goTab(item)"
      >
        <view class="nav-icon-wrap">
          <image
            :src="item.key === active ? item.activeIcon : item.icon"
            class="nav-icon"
            mode="aspectFit"
          />
          <text
            v-if="item.key === 'restock' && restockCount > 0"
            class="nav-badge"
          >
            {{ restockCount > 99 ? "99+" : restockCount }}
          </text>
        </view>
        <text class="nav-label">{{ item.label }}</text>
      </view>

      <!-- 中置微凸起智能入库圆钮 -->
      <view class="fab-slot" @click="handleFabClick">
        <view class="fab-btn-wrap">
          <view class="fab-pulse" />
          <view
            class="fab-circle xs-pressable"
            :class="{ 'is-open': recognizeStore.intakeSheetOpen }"
          >
            <text class="fab-plus">+</text>
          </view>
        </view>
        <text class="fab-label">入库</text>
      </view>

      <view
        v-for="item in rightTabs"
        :key="item.key"
        class="nav-item xs-pressable"
        :class="{ 'is-active': item.key === active }"
        @click="goTab(item)"
      >
        <view class="nav-icon-wrap">
          <image
            :src="item.key === active ? item.activeIcon : item.icon"
            class="nav-icon"
            mode="aspectFit"
          />
        </view>
        <text class="nav-label">{{ item.label }}</text>
      </view>
    </view>
  </view>

  <IntakeActionSheet />
</template>

<style scoped>
.bottom-nav {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 40;
  height: auto;
  box-sizing: border-box;
  padding-bottom: constant(safe-area-inset-bottom);
  padding-bottom: env(safe-area-inset-bottom);
  background-color: #FFFFFF;
  border-top: 1px solid #DFEAE5;
  box-shadow: 0 -4px 16px rgba(17, 24, 22, 0.05);
  overflow: visible;
}

.bottom-nav-inner {
  width: 100%;
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: space-around;
  box-sizing: border-box;
}

/* #ifdef H5 */
.bottom-nav {
  left: 50%;
  right: auto;
  transform: translateX(-50%);
  width: 100%;
  max-width: var(--app-max-width, 100%);
}
/* #endif */

.nav-item {
  flex: 1;
  height: 60px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  padding: 0;
  box-sizing: border-box;
  cursor: pointer;
}

.nav-icon-wrap {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 24px;
}

.nav-icon {
  width: 22px;
  height: 22px;
  display: block;
  transition: transform 0.18s ease;
}

.nav-item.is-active .nav-icon {
  transform: scale(1.08);
}

.nav-label {
  font-size: 11px;
  line-height: 15px;
  font-weight: 600;
  color: var(--text-muted, #64746F);
}

.nav-item.is-active .nav-label {
  color: var(--color-primary-dark, #0A4D46);
  font-weight: 700;
}

.nav-badge {
  position: absolute;
  top: -4px;
  right: -10px;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background-color: var(--status-urgent, #A61B1B);
  color: #FFFFFF;
  font-size: 10px;
  font-weight: 700;
  line-height: 16px;
  text-align: center;
}

.fab-slot {
  flex: 1;
  height: 60px;
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  box-sizing: border-box;
  cursor: pointer;
}

.fab-btn-wrap {
  position: relative;
  width: 42px;
  height: 42px;
  margin-top: -10px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.fab-pulse {
  position: absolute;
  top: 0;
  left: 0;
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background-color: var(--color-primary, #0D7A6F);
  animation: xsFabPulse 2.8s ease-out infinite;
  pointer-events: none;
}

.fab-circle {
  position: relative;
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background: linear-gradient(135deg, #0D7A6F 0%, #149688 100%);
  border: 2px solid #FFFFFF;
  box-shadow: 0 5px 14px rgba(13, 122, 111, 0.3);
  display: flex;
  align-items: center;
  justify-content: center;
  transition: transform 0.24s cubic-bezier(0.22, 1, 0.36, 1), background-color 0.2s ease;
}

.fab-circle.is-open {
  transform: rotate(45deg);
  background: #0A4D46;
}

.fab-plus {
  color: #FFFFFF;
  font-size: 24px;
  font-weight: 500;
  line-height: 1;
}

.fab-label {
  font-size: 11px;
  line-height: 15px;
  font-weight: 700;
  color: var(--color-primary-dark, #0A4D46);
}
</style>
