<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
defineProps<{ files: string[]; name: string }>();
const selected = defineModel<string>({ required: true });
</script>

<template>
  <div v-if="files.length === 0" class="start-empty">
    No <code>.round</code> files in <code>data/</code>. Run
    <code>ceopardy init</code> or add one.
  </div>
  <div v-else class="start-files" role="radiogroup">
    <label v-for="file in files" :key="file" class="start-file">
      <input v-model="selected" type="radio" :name="name" :value="file" />
      {{ file }}
    </label>
  </div>
</template>
