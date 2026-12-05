<script setup lang="ts">
import type { ManaColor } from '../decks'
import ManaCost from './ManaCost.vue'

defineProps<{ colors: ManaColor[]; known: boolean; cardCount: number }>()
const names: Record<ManaColor, string> = { W: 'Balta', U: 'Mėlyna', B: 'Juoda', R: 'Raudona', G: 'Žalia' }
</script>

<template>
  <div class="deck-colors">
    <template v-if="cardCount > 0">
      <ul v-if="colors.length" class="mana-list" aria-label="Kaladės spalvos">
        <li v-for="color in colors" :key="color">
          <ManaCost :cost="`{${color}}`" :label="names[color]" />
        </li>
      </ul>
      <span v-if="!known" class="muted color-status">Spalvos nenustatytos</span>
      <ManaCost v-else-if="!colors.length" cost="{C}" label="Bespalvė kaladė" />
    </template>
  </div>
</template>
