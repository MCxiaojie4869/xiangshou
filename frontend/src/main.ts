import { createSSRApp } from "vue";
import { createPinia } from "pinia";
import App from "./App.vue";

// #ifdef H5
import "@dcloudio/uni-h5/style/picker.css";
import "@dcloudio/uni-components/style/picker-view.css";
import "@dcloudio/uni-components/style/picker-view-column.css";
// #endif

export function createApp() {
  const app = createSSRApp(App);
  const pinia = createPinia();
  app.use(pinia);
  return {
    app,
    Pinia: pinia,
  };
}
