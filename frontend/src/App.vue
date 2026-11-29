<script setup lang="ts">
import { onLaunch } from "@dcloudio/uni-app";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";

onLaunch(() => {
  const userStore = useUserStore();
  userStore.hydrate();
  const uiStore = useUiStore();
  uiStore.hydrate();
});
</script>

<style>
@import "./styles/animations.css";
@import "./styles/responsive.css";

page {
  --app-max-width: 100%;
  --bg-page: #F6F8F7;
  --bg-card: #FFFFFF;
  --color-primary: #0D7A6F;
  --color-primary-dark: #0A4D46;
  --color-primary-soft: #E6F4F2;
  --text-main: #111816;
  --text-secondary: #3C4D47;
  --text-muted: #64746F;
  --border-line: #D2DDD8;
  --status-safe: #0D7A6F;
  --status-safe-bg: #E6F4F2;
  --status-warning: #B45309;
  --status-warning-bg: #FEF3C7;
  --status-urgent: #A61B1B;
  --status-urgent-bg: #FEE2E2;
  --status-expired: #A61B1B;
  --status-expired-bg: #FDE8E8;
  --status-empty: #52635D;
  --status-empty-bg: #ECEFED;

  background-color: var(--bg-page);
  color: var(--text-main);
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", "Microsoft YaHei", sans-serif;
  font-size: 14px;
  line-height: 1.5;
  box-sizing: border-box;
}

/* #ifdef H5 */
:root {
  --app-max-width: 100%;
  --bg-page: #F6F8F7;
  --bg-card: #FFFFFF;
  --color-primary: #0D7A6F;
  --color-primary-dark: #0A4D46;
  --color-primary-soft: #E6F4F2;
  --text-main: #111816;
  --text-secondary: #3C4D47;
  --text-muted: #64746F;
  --border-line: #D2DDD8;
  --status-safe: #0D7A6F;
  --status-safe-bg: #E6F4F2;
  --status-warning: #B45309;
  --status-warning-bg: #FEF3C7;
  --status-urgent: #A61B1B;
  --status-urgent-bg: #FEE2E2;
  --status-expired: #A61B1B;
  --status-expired-bg: #FDE8E8;
  --status-empty: #52635D;
  --status-empty-bg: #ECEFED;
}
/* #endif */

view,
text,
input,
textarea,
button,
scroll-view {
  box-sizing: border-box;
}

button::after {
  border: none;
}

/* #ifdef H5 */
html,
body {
  margin: 0;
  padding: 0;
  background-color: #EBF0EE;
  min-height: 100vh;
}

uni-app {
  max-width: var(--app-max-width, 100%);
  margin: 0 auto;
  min-height: 100vh;
  background-color: #F6F8F7;
  box-shadow: 0 0 24px rgba(17, 24, 22, 0.08);
  position: relative;
}

html,
body,
uni-scroll-view,
uni-scroll-view .uni-scroll-view,
.chip-scroll,
.tab-scroll,
.guide-scroll,
.modal-card {
  scrollbar-width: none;
  -ms-overflow-style: none;
}

html::-webkit-scrollbar,
body::-webkit-scrollbar,
uni-scroll-view::-webkit-scrollbar,
uni-scroll-view .uni-scroll-view::-webkit-scrollbar,
.chip-scroll::-webkit-scrollbar,
.tab-scroll::-webkit-scrollbar,
.guide-scroll::-webkit-scrollbar,
.modal-card::-webkit-scrollbar {
  display: none;
  width: 0 !important;
  height: 0 !important;
  background: transparent;
}
/* #endif */

.page-shell {
  min-height: 100vh;
  background-color: var(--bg-page);
  padding: 14px 14px 92px;
  padding-bottom: calc(92px + env(safe-area-inset-bottom));
}

.card {
  background-color: var(--bg-card);
  border: 1px solid var(--border-line);
  border-radius: 12px;
  padding: 14px;
}

.btn-primary {
  background-color: var(--color-primary);
  color: #FFFFFF;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  height: 42px;
  line-height: 42px;
  padding: 0 16px;
  margin: 0;
}

.btn-primary:active {
  background-color: var(--color-primary-dark);
}

.btn-primary[disabled] {
  background-color: #9BB8B4;
  color: #F6F8F7;
}

.btn-outline {
  background-color: #FFFFFF;
  color: var(--color-primary-dark);
  border: 1px solid var(--color-primary);
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  height: 42px;
  line-height: 40px;
  padding: 0 16px;
  margin: 0;
}

.btn-danger-outline {
  background-color: #FFFFFF;
  color: var(--status-urgent);
  border: 1px solid #E5A9A9;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 600;
  height: 36px;
  line-height: 34px;
  padding: 0 12px;
  margin: 0;
}

@media screen and (min-width: 768px) {
  page,
  :root {
    --app-max-width: 780px;
  }
}

@media screen and (min-width: 1120px) {
  page,
  :root {
    --app-max-width: 1040px;
  }
}
</style>
