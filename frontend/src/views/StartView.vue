<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api } from "@/api";
import { useGameStore } from "@/stores/game";

const router = useRouter();
const game = useGameStore();

const roundfiles = ref<string[]>([]);
const showRoundfiles = ref(false);
const showNextRoundfiles = ref(false);
const rounds = ref<1 | 2>(1);
const mustInit = ref(true);

onMounted(async () => {
  roundfiles.value = await api.roundfiles();
  // If a game has already been played the server lets us resume it.
  mustInit.value = !game.initialized
    ? true
    : game.game_state === "uninitialized";
});

async function startNew(filename: string): Promise<void> {
  await api.init({ action: "new", name: filename, rounds: rounds.value });
  await game.refresh();
  router.push({ name: "host" });
}

async function startNextRound(filename: string): Promise<void> {
  await api.init({ action: "next-round", name: filename });
  await game.refresh();
  router.push({ name: "host" });
}

async function resume(): Promise<void> {
  await api.init({ action: "resume" });
  await game.refresh();
  router.push({ name: "host" });
}
</script>

<template>
  <div class="start-container container-light">
    <div style="flex-grow: 1" />
    <div class="start-title">Ceopardy!</div>

    <div class="start-menu">
      <i class="fa-solid fa-arrow-right animate-horizontal-right" />
      <a @click="showRoundfiles = !showRoundfiles">New Game</a>
      <i class="fa-solid fa-arrow-left animate-horizontal-left" />
    </div>

    <div v-if="showRoundfiles" class="start-menu">
      <template v-for="n in [1, 2] as const" :key="n">
        <span v-if="n > 1" style="color: #d5c19c"> · </span>
        <a
          :style="{ fontWeight: rounds === n ? 'bold' : 'normal' }"
          @click="rounds = n"
          >{{ n }} {{ n === 1 ? "round" : "rounds" }}</a
        >
      </template>
    </div>

    <div v-if="showRoundfiles" class="start-menu">
      <template v-for="(file, i) in roundfiles" :key="file">
        <span v-if="i > 0" style="color: #d5c19c"> · </span>
        <a @click="startNew(file)">{{ file }}</a>
      </template>
      <div v-if="roundfiles.length === 0" style="margin-top: 10px">
        No round files found in <code>data/</code>.
      </div>
    </div>

    <template v-if="!mustInit && game.isBetweenRounds">
      <div class="start-menu">
        <a @click="showNextRoundfiles = !showNextRoundfiles"
          >Start Round {{ game.round + 1 }}</a
        >
      </div>

      <div v-if="showNextRoundfiles" class="start-menu">
        <template v-for="(file, i) in roundfiles" :key="file">
          <span v-if="i > 0" style="color: #d5c19c"> · </span>
          <a @click="startNextRound(file)">{{ file }}</a>
        </template>
        <div v-if="roundfiles.length === 0" style="margin-top: 10px">
          No round files found in <code>data/</code>.
        </div>
      </div>
    </template>

    <div
      v-if="!mustInit && (game.isBetweenRounds || game.isFinished)"
      class="start-menu"
    >
      <i class="fa-solid fa-rotate-left" />
      <a @click="resume">{{
        game.rounds > 1 ? `Resume Round ${game.round}` : "Resume Last Game"
      }}</a>
    </div>

    <div style="flex-grow: 1" />
  </div>
</template>
