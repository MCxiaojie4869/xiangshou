<script setup lang="ts">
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

interface NavItem {
  key: NavKey;
  label: string;
  symbol: string;
  url: string;
}

const navItems: NavItem[] = [
  { key: "home", label: "药箱", symbol: "箱", url: "/pages/home/index" },
  { key: "restock", label: "补货", symbol: "补", url: "/pages/restock/index" },
  { key: "logs", label: "流水", symbol: "记", url: "/pages/logs/index" },
  { key: "family", label: "家庭", symbol: "家", url: "/pages/family/index" },
];

function goTab(item: NavItem): void {
  if (item.key === props.active) return;
  uni.reLaunch({ url: item.url });
}
</script>

<template>
  <view class="bottom-nav">
    <view
      v-for="item in navItems"
      :key="item.key"
      class="nav-item"
      :class="{ 'is-active': item.key === active }"
      @click="goTab(item)"
    >
      <view class="nav-icon-wrap">
        <text class="nav-symbol">{{ item.symbol }}</text>
        <text
          v-if="item.key === 'restock' && restockCount > 0"
          class="nav-badge"
        >
          {{ restockCount > 99 ? "99+" : restockCount }}
        </text>
      </view>
      <text class="nav-label">{{ item.label }}</text>
    </view>
  </view>
</template>

<style scoped>
.bottom-nav {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 40;
  height: 64px;
  padding-bottom: env(safe-area-inset-bottom);
  background-color: #FFFFFF;
  border-top: 1px solid var(--border-line);
  display: flex;
  align-items: center;
  justify-content: space-around;
}

/* #ifdef H5 */
.bottom-nav {
  left: 50%;
  right: auto;
  transform: translateX(-50%);
  width: 100%;
  max-width: 520px;
}
/* #endif */

.nav-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  padding: 6px 0;
  cursor: pointer;
}

.nav-icon-wrap {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
}

.nav-symbol {
  width: 26px;
  height: 26px;
  border-radius: 8px;
  background-color: #EEF3F1;
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  line-height: 26px;
}

.nav-item.is-active .nav-symbol {
  background-color: var(--color-primary);
  color: #FFFFFF;
}

.nav-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary);
}

.nav-item.is-active .nav-label {
  color: var(--color-primary-dark);
  font-weight: 700;
}

.nav-badge {
  position: absolute;
  top: -5px;
  right: -11px;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background-color: var(--status-urgent);
  color: #FFFFFF;
  font-size: 10px;
  font-weight: 700;
  line-height: 16px;
  text-align: center;
}
</style>
