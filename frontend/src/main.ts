import { createApp } from "vue";

import App from "./App.vue";
import { router } from "./router";
import "@fontsource/barlow-condensed/600.css";
import "@fontsource/barlow-condensed/700.css";
import "@fontsource-variable/inter";
import "./style.css";

createApp(App).use(router).mount("#app");
