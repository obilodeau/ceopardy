<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { api } from "@/api";
import RoundFilePicker from "@/components/RoundFilePicker.vue";
import { useGameStore } from "@/stores/game";
import type { InitPayload } from "@/types";

const router = useRouter();
const game = useGameStore();

const roundfiles = ref<string[]>([]);
const rounds = ref<1 | 2>(1);
const newGameFile = ref("");
const nextRoundFile = ref("");
const showNewGame = ref(false);
const error = ref("");

const hasGame = computed(
  () => game.initialized && game.game_state !== "uninitialized",
);
const nextRound = computed(() => game.round + 1);

onMounted(async () => {
  roundfiles.value = await api.roundfiles();
  newGameFile.value = roundfiles.value[0] ?? "";
});

// The game state may land after the file list, so follow both.
watch([roundfiles, () => game.round_file], ([files, played]) => {
  nextRoundFile.value = files.find((f) => f !== played) ?? files[0] ?? "";
});

async function init(payload: InitPayload): Promise<void> {
  error.value = "";
  try {
    await api.init(payload);
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e);
    return;
  }
  await game.refresh();
  router.push({ name: "host" });
}
</script>

<template>
  <div class="start-container container-light">
    <div style="flex-grow: 1" />
    <div class="start-title">Ceopardy!</div>

    <div v-if="game.isBetweenRounds" class="start-status">
      Round {{ game.round }} of {{ game.rounds }} is over.<br />
      Scores carry into round {{ nextRound }}.
    </div>
    <div v-else-if="game.isFinished" class="start-status">Game over.</div>

    <section v-if="game.isBetweenRounds" class="start-panel">
      <h2>Start round {{ nextRound }}</h2>
      <h3>Round {{ nextRound }} file <small>(data/*.round)</small></h3>
      <RoundFilePicker
        v-model="nextRoundFile"
        :files="roundfiles"
        name="next-round-file"
      />
      <button
        class="start-button"
        :disabled="!nextRoundFile"
        @click="init({ action: 'next-round', name: nextRoundFile })"
      >
        <i class="fa-solid fa-play" /> Start round {{ nextRound }}
      </button>
    </section>

    <div v-if="game.isBetweenRounds || game.isFinished" class="start-menu">
      <a @click="init({ action: 'resume' })">
        <i class="fa-solid fa-rotate-left" />
        {{
          game.rounds > 1 ? `Resume round ${game.round}` : "Resume last game"
        }}
      </a>
    </div>

    <div v-if="hasGame && !showNewGame" class="start-menu">
      <a @click="showNewGame = true"
        ><i class="fa-solid fa-plus" /> New game…</a
      >
    </div>

    <section v-if="!hasGame || showNewGame" class="start-panel">
      <h2>New game</h2>
      <p v-if="hasGame" class="start-hint">
        The current game is backed up first.
      </p>

      <h3>1. Number of rounds</h3>
      <div class="start-segmented" role="radiogroup">
        <label :class="{ selected: rounds === 1 }">
          <input v-model="rounds" type="radio" name="rounds" :value="1" />
          One round
        </label>
        <label :class="{ selected: rounds === 2 }">
          <input v-model="rounds" type="radio" name="rounds" :value="2" />
          Two rounds
        </label>
      </div>

      <h3>2. Round 1 file <small>(data/*.round)</small></h3>
      <RoundFilePicker
        v-model="newGameFile"
        :files="roundfiles"
        name="new-game-file"
      />
      <p v-if="rounds === 2" class="start-hint">
        You'll pick the round 2 file when round 1 ends.
      </p>

      <button
        class="start-button"
        :disabled="!newGameFile"
        @click="init({ action: 'new', name: newGameFile, rounds })"
      >
        <i class="fa-solid fa-play" /> Start game
      </button>
    </section>

    <div v-if="error" class="start-error">{{ error }}</div>

    <div style="flex-grow: 1" />
  </div>
</template>
