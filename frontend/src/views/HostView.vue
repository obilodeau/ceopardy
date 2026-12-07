<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { api } from "@/api";
import { ordinal } from "@/ordinal";
import { useGameStore } from "@/stores/game";

import HostBoard from "@/components/HostBoard.vue";
import HostControls from "@/components/HostControls.vue";
import HostHeaderDrawer from "@/components/HostHeaderDrawer.vue";
import HostFooterDrawer from "@/components/HostFooterDrawer.vue";
import TeamScoringPanel from "@/components/TeamScoringPanel.vue";

type AnswerMap = Record<string, number>;

const router = useRouter();
const game = useGameStore();

// Local form state for the per-team answer sliders.
const answers = ref<AnswerMap>({});

// Teams the server already has locked out start on "Bad", so a host reload
// mid-clue keeps the sliders and the lock-out in agreement.
function resetAnswers(): void {
  const next: AnswerMap = {};
  for (const t of game.teams)
    next[t.tid] = game.lockedOut.includes(t.tid) ? -1 : 0;
  answers.value = next;
}

onMounted(async () => {
  game.isHost = true;
  if (!game.initialized) await game.refresh();
  if (!game.isInProgress) {
    router.push({ name: "start" });
    return;
  }
  resetAnswers();
});

// Whenever a new question gets selected, reset the slider values so we don't
// carry state from a previous question.
watch(
  () => game.activeQuestionId,
  (qid, oldQid) => {
    if (qid !== oldQid) resetAnswers();
  },
);

// ---- Buzzer handling ----
// The server owns the lock and the race: it opens on question select, closes
// on a buzz or a deselect, awards the buzz (team select + sound) itself, and
// still places teams that buzz after the winner.
function toggleBuzzers(): void {
  api.setBuzzers(game.buzzersOpen ? "close" : "open");
}

// Keyboard events from the emulated-keyboard buzzers, sent even while closed
// so a late press is still placed. Typing a team name is not a buzz, but a
// scoring slider keeps focus after use and must not swallow the next buzz.
function onKeyPress(e: KeyboardEvent): void {
  const target = e.target as HTMLElement | null;
  if (target?.closest("input:not([type=range]), textarea, [contenteditable]"))
    return;
  // Only numeric keys 1..N.
  const num = parseInt(e.key, 10);
  if (!Number.isInteger(num)) return;
  if (num < 1 || num > game.teams.length) return;
  api.buzz(`team${num}`);
}

onMounted(() => {
  window.addEventListener("keypress", onKeyPress);
});

// ---- Question selection ----
async function onSelectQuestion(qid: string): Promise<void> {
  if (game.activeQuestionId === qid) {
    await api.deselectQuestion();
    return;
  }
  const data = await api.selectQuestion(qid);
  if (data?.dailydouble) {
    if (data.dailydouble_range) game.dailydouble_range = data.dailydouble_range;
    if (data.team) game.ui_state.team = data.team;
    api.sound("dailydouble");
  }
}

// ---- Submitting answers ----
async function submitAnswers(): Promise<void> {
  if (!game.activeQuestionId) return;
  const payload = { id: game.activeQuestionId, answers: answers.value };
  const res = await api.submitAnswer(payload);
  if (res?.result === "success") {
    await api.deselectQuestion();
  }
}

// ---- Roulette / finish / sounds ----
function onRoulette(): void {
  api.roulette();
}
async function onFinish(): Promise<void> {
  const message = game.hasNextRound
    ? `End round ${game.round}? You'll pick the round ${game.round + 1} file next.`
    : game.finalNext
      ? "End the board and start Final Jeopardy?"
      : "End the game? This is the last round.";
  if (window.confirm(message)) {
    const res = await api.finish();
    if (res?.final) {
      await game.refresh();
      router.push({ name: "host-final" });
    } else {
      router.push({ name: "start" });
    }
  }
}
function playTimeout(): void {
  api.sound("timeout");
}

// Sounds are not played here any more: the host asks the server to
// broadcast a cue and every client decides for itself whether to make noise
// (the host normally, the viewer in online mode).
function toggleThinking(): void {
  api.sound("thinking", game.isThinking ? "stop" : "play");
}

// A team marked "Bad" is locked out for the rest of the clue. Marking one
// re-opens the buzzers for the others; un-marking one (the host correcting a
// slider) only lifts its lock-out.
watch(
  () =>
    game.teams
      .filter((t) => answers.value[t.tid] === -1)
      .map((t) => t.tid)
      .join(","),
  (now, before) => {
    if (now === game.lockedOut.join(",")) return;
    const wrong = now.split(",").filter(Boolean);
    const joined = wrong.some((tid) => !before.split(",").includes(tid));
    api.setBuzzers(joined ? "open" : undefined, wrong);
  },
);

const activeHtml = computed(() => {
  if (game.isDailyDouble && !game.isDailyDoubleRevealed) {
    return "<p>Daily Double!<br/>Please input user bet.</p>";
  }
  return game.active_question?.text ?? "";
});

// "1st Team 2 212 ms · 2nd Team 1 +48 ms" after a buzzer race, keyboard or
// web, for settling disputes. Teams that buzz after the winner are appended,
// so a late one can judge faster than the winner: margins stop at +0.
// Reactions under the human floor are flagged.
const buzzResult = computed(() => {
  const entries = game.lastBuzz?.entries ?? [];
  const fastest = entries[0]?.reaction_ms ?? 0;
  return entries.map((e, i) => ({
    tid: e.tid,
    place: ordinal(i + 1),
    text:
      `${game.teamByTid(e.tid)?.name ?? e.tid} ` +
      (i === 0
        ? `${Math.round(e.reaction_ms)} ms`
        : `+${Math.max(0, Math.round(e.reaction_ms - fastest))} ms`),
    suspicious: e.suspicious,
  }));
});

const canRevealDailyDouble = computed(
  () =>
    game.isDailyDouble &&
    !game.isDailyDoubleRevealed &&
    game.dailydouble_wager != null,
);

async function onRevealDailyDouble(): Promise<void> {
  await api.revealDailyDouble();
}
</script>

<template>
  <div class="container-host">
    <HostHeaderDrawer />

    <!-- Spacer for the top arrow -->
    <div class="container-all container-light" style="height: 35px" />

    <HostBoard @select="onSelectQuestion" />

    <div class="container-bottom container-all container-light">
      <HostControls
        :buzzers-locked="!game.buzzersOpen"
        @roulette="onRoulette"
        @timeout="playTimeout"
        @thinking="toggleThinking"
        @toggle-buzzers="toggleBuzzers"
        @submit="submitAnswers"
        @finish="onFinish"
      />

      <form class="container-bottom-middle" @submit.prevent="submitAnswers">
        <TeamScoringPanel
          v-for="(team, idx) in game.teams"
          :key="team.tid"
          :team="team"
          :idx="idx"
          :answers="answers"
          @update:answers="answers = $event"
        />
      </form>

      <div class="container-bottom-right">
        <div class="black-box flex-small-pad">
          <div class="box-fake-overlay">
            <div class="box-ceopardy box-question-host" v-html="activeHtml" />
            <div v-if="buzzResult.length" class="buzz-result">
              <span v-for="e in buzzResult" :key="e.tid">
                <span class="buzz-place">{{ e.place }}</span>
                {{ e.text }}
                <i
                  v-if="e.suspicious"
                  class="fa-solid fa-triangle-exclamation"
                  title="Faster than a human reaction: possibly automated"
                />
              </span>
            </div>
            <button
              v-if="canRevealDailyDouble"
              type="button"
              class="dd-reveal-btn"
              @click="onRevealDailyDouble"
            >
              <i class="fa-solid fa-eye" /> Reveal clue
            </button>
          </div>
        </div>
      </div>
    </div>

    <div class="container-all container-light" style="height: 35px" />

    <HostFooterDrawer />
  </div>
</template>
