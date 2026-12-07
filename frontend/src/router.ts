// SPDX-License-Identifier: GPL-3.0-or-later
import { createRouter, createWebHistory } from "vue-router";

import ViewerView from "@/views/ViewerView.vue";
import HostView from "@/views/HostView.vue";
import HostFinalView from "@/views/HostFinalView.vue";
import StartView from "@/views/StartView.vue";
import { useGameStore } from "@/stores/game";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "viewer", component: ViewerView },
    { path: "/viewer", redirect: "/" },
    { path: "/host", name: "host", component: HostView },
    { path: "/host/final", name: "host-final", component: HostFinalView },
    { path: "/start", name: "start", component: StartView },
    // catch-all -> viewer
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
});

// Redirect to /start when visiting /host while the game has not been setup
// yet, and between the board and the final page by the game's state.
router.beforeEach(async (to) => {
  if (to.name !== "host" && to.name !== "host-final") return true;
  const game = useGameStore();
  if (!game.initialized) {
    await game.refresh();
  }
  if (!game.isInProgress) {
    return { name: "start" };
  }
  if (to.name === "host" && game.isFinal) return { name: "host-final" };
  if (to.name === "host-final" && !game.isFinal) return { name: "host" };
  return true;
});

export default router;
