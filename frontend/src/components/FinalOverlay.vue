<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
// What the crowd sees during Final Jeopardy, as chosen by the host: the
// category, the clue, a team's answer and wager as drawn, or the scores.
import { computed } from "vue";

import StrokeView from "@/canvas/StrokeView.vue";
import { isEmpty } from "@/canvas/strokes";
import { useGameStore } from "@/stores/game";

const game = useGameStore();
const final = computed(() => (game.isFinal ? game.final : null));
const shown = computed(() => {
  const f = final.value;
  if (!f || !f.tid || (f.display !== "answer" && f.display !== "wager"))
    return null;
  const team = f.shown[f.tid];
  return team ? { tid: f.tid, ...team } : null;
});
const ranked = computed(() =>
  [...game.teams].sort((a, b) => b.score - a.score),
);
</script>

<template>
  <Transition name="fade">
    <div
      v-if="final"
      class="container-game container-absolute container-all final-overlay"
    >
      <div class="final-screen">
        <div class="black-box flex-pad">
          <div class="container-question row-ceopardy flex-vertical-pad">
            <div class="col-ceopardy flex-horizontal-pad">
              <div
                v-if="final.display === 'clue' && final.clue"
                class="box-ceopardy box-question-viewer"
                v-html="final.clue"
              />
              <div
                v-else-if="shown"
                class="box-ceopardy box-question-viewer reveal"
              >
                <div class="team-name">
                  <StrokeView
                    v-if="!isEmpty(shown.drawings.name)"
                    canvas="name"
                    :strokes="shown.drawings.name ?? []"
                    :redactions="shown.redactions.name ?? []"
                  />
                  <p v-else>{{ shown.name }}</p>
                </div>
                <div class="sheets" :class="{ both: !!shown.drawings.wager }">
                  <figure>
                    <figcaption>Answer</figcaption>
                    <StrokeView
                      canvas="answer"
                      :strokes="shown.drawings.answer ?? []"
                      :redactions="shown.redactions.answer ?? []"
                    />
                  </figure>
                  <figure v-if="shown.drawings.wager">
                    <figcaption>Wager</figcaption>
                    <StrokeView
                      canvas="wager"
                      :strokes="shown.drawings.wager"
                      :redactions="shown.redactions.wager ?? []"
                    />
                  </figure>
                </div>
              </div>
              <div
                v-else-if="final.display === 'scores'"
                class="box-ceopardy box-question-viewer scores"
              >
                <p>Final Jeopardy</p>
                <ol>
                  <li v-for="t in ranked" :key="t.tid">
                    <span>{{ t.name }}</span> <span>${{ t.score }}</span>
                  </li>
                </ol>
              </div>
              <div v-else class="box-ceopardy box-question-viewer category">
                <p class="title">Final Jeopardy</p>
                <p>{{ final.category }}</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
/* Over the board's categories too, down to the team scores. */
.final-screen {
  height: calc(78% - 30px);
}
.category {
  flex-direction: column;
}
.category .title {
  font-size: calc(2vh + 1.2vw);
  color: #ffffff;
  margin-bottom: 2vh;
}
.reveal {
  flex-direction: column;
  justify-content: flex-start;
  gap: 1.5vh;
  padding: 1.5vh;
  box-sizing: border-box;
}
.team-name {
  width: min(40%, 28vh);
}
.team-name p {
  font-size: calc(2.5vh + 1.5vw);
}
.sheets {
  display: flex;
  gap: 2vw;
  width: 100%;
  justify-content: center;
}
.sheets figure {
  margin: 0;
  width: min(80%, 100vh);
}
.sheets.both figure {
  width: min(49%, 88vh);
}
figcaption {
  color: #ffffff;
  text-shadow: var(--ceopardy-text-shadow);
  font-size: calc(1vh + 0.8vw);
  margin-bottom: 0.5vh;
}
.scores {
  flex-direction: column;
}
.scores ol {
  list-style: none;
  padding: 0;
  margin: 2vh 0 0;
  min-width: 50%;
}
.scores li {
  display: flex;
  justify-content: space-between;
  gap: 4vw;
  color: var(--ceopardy-gold);
  text-shadow: var(--ceopardy-text-shadow);
  font-size: calc(2vh + 1.5vw);
  line-height: 130%;
}
</style>
