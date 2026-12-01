<script setup lang="ts">
import { computed, ref } from 'vue'

const props = defineProps<{ cost: string; label?: string }>()
const symbols = computed(() => props.cost.match(/\{[^{}]+\}|\/\/|[^\s{}]+/g) ?? [])
const unavailable = ref(new Set<string>())

function icon(symbol: string) {
  const code = symbol.slice(1, -1).replaceAll('/', '').toUpperCase()
  return `https://svgs.scryfall.io/card-symbols/${encodeURIComponent(code)}.svg`
}
</script>

<template>
  <span class="mana-cost" role="img" :aria-label="label || `Manos kaina: ${cost}`" :title="label || cost">
    <template v-for="(symbol, index) in symbols" :key="index">
      <img v-if="symbol.startsWith('{') && !unavailable.has(symbol)" :src="icon(symbol)" alt=""
        @error="unavailable.add(symbol)">
      <span v-else aria-hidden="true">{{ symbol.startsWith('{') ? symbol.slice(1, -1) : symbol }}</span>
    </template>
  </span>
</template>

<style scoped>
.mana-cost { display: inline-flex; align-items: center; flex-wrap: wrap; gap: 2px; vertical-align: middle; }
.mana-cost img { width: 1.15em; height: 1.15em; }
</style>
