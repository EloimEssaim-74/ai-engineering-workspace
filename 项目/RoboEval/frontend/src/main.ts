import { createApp } from "vue";
import { createPinia } from "pinia";
import { createRouter, createWebHashHistory } from "vue-router";
import App from "./App.vue";
import "./theme.scss";
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: "/", component: () => import("./Welcome.vue") },
    { path: "/projects", component: () => import("./Workspace.vue") },
    {
      path: "/projects/desktop/workbench",
      component: () => import("./Workbench.vue"),
    },
    { path: "/resources", component: () => import("./Resources.vue") },
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
});
createApp(App).use(createPinia()).use(router).mount("#app");
