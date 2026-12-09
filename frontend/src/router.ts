import { createRouter, createWebHistory } from "vue-router";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "analyze", component: () => import("./views/AnalyzeView.vue") },
    { path: "/history", name: "history", component: () => import("./views/HistoryView.vue") },
    {
      path: "/history/:id",
      name: "decision",
      component: () => import("./views/DecisionView.vue"),
      props: true,
    },
    { path: "/evaluation", name: "evaluation", component: () => import("./views/EvalView.vue") },
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
});
