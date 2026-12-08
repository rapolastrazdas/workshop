<script setup lang="ts">
import type { DeckCard, DeckCardAction } from '../decks'
import type { Counts } from '../synergy'
import ManaCost from './ManaCost.vue'

defineProps<{ counts: Record<string, Counts>; label: string; count: number; cards: DeckCard[]; disabled: boolean; maybeboard?: boolean }>()
defineEmits<{
  findSlot: [card: DeckCard]
  open: [card: DeckCard]
  edit: [card: DeckCard, action: DeckCardAction]
}>()

</script>

<template>
  <section class="deck-card-group" :class="{ 'maybeboard-panel': maybeboard }">
    <component :is="maybeboard ? 'h2' : 'h3'" class="group-title">{{ label }} ({{ count }})</component>
    <ul v-if="cards.length" class="deck-card-list">
      <li v-for="card in cards" :key="card.oracle_id">
        <span class="card-quantity">{{ card.quantity }}×</span>
        <button class="deck-card-name" type="button" :title="card.name ?? undefined" @click="$emit('open', card)">
          {{ card.name ?? 'Nežinoma korta' }}
        </button>
        <ManaCost v-if="card.mana_cost" class="deck-mana-cost" :cost="card.mana_cost" />
        <span v-else class="deck-mana-cost">{{ card.mana_cost === null ? '—' : '' }}</span>
        <div class="card-actions">
          <button type="button" :disabled="disabled" aria-label="Padidinti kiekį" title="Padidinti kiekį" @click="$emit('edit', card, 'add')">+</button>
          <button type="button" :disabled="disabled" aria-label="Sumažinti kiekį" title="Sumažinti kiekį" @click="$emit('edit', card, 'decrease')">−</button>
          <button type="button" :disabled="disabled"
            :aria-label="maybeboard ? 'Perkelti į pagrindines' : 'Perkelti į svarstomas'"
            :title="maybeboard ? 'Perkelti į pagrindines' : 'Perkelti į svarstomas'"
            @click="$emit('edit', card, 'move')">{{ maybeboard ? '←' : '→' }}</button>
          <button type="button" :disabled="disabled" aria-label="Pašalinti" title="Pašalinti" @click="$emit('edit', card, 'remove')">×</button>
        </div>
        <span class="relation-counts" title="Įgalinama ir įgalina (be manos ryšių)">
          <span>↙ Įgalinama: {{ counts[card.oracle_id]?.enabled_by_count ?? '—' }}</span>
          <span>↗ Įgalina: {{ counts[card.oracle_id]?.enables_count ?? '—' }}</span>
        </span>
        <button v-if="maybeboard" class="button find-slot" :disabled="disabled" @click="$emit('findSlot', card)">Rasti vietą</button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.deck-card-group { min-width: 0; }
.group-title { margin: 0 0 8px; padding: 5px 10px; border-radius: 6px; background: #e8edf2; font-size: 15px; }
.maybeboard-panel { padding: 16px; border: 1px solid #d5dee8; border-radius: 8px; background: #f1f5f9; }
.maybeboard-panel .group-title { padding: 0; background: none; font-size: 17px; }
.deck-card-list { display: grid; gap: 6px; list-style: none; margin: 0; padding: 0; }
.deck-card-list li {
  display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto;
  align-items: center; gap: 7px; min-width: 0; padding: 5px 8px;
  border: 1px solid #cbd5e1; border-radius: 6px; background: #fff; font-size: 14px;
}
.relation-counts { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 10px; font-size: 12px; color: #475569; }
.find-slot { grid-column: 1 / -1; justify-self: start; }
.card-quantity { font-weight: 650; }
.deck-card-name {
  min-width: 0; padding: 2px 0; border: 0; background: transparent; color: inherit;
  overflow: hidden; white-space: nowrap; text-overflow: ellipsis; text-align: left; cursor: pointer;
}
.deck-card-name:hover { text-decoration: underline; }
.deck-mana-cost { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 2px; max-width: 86px; }
.card-actions { display: flex; gap: 3px; }
.card-actions button {
  display: grid; place-items: center; width: 25px; height: 25px; padding: 0;
  border: 1px solid #94a3b8; border-radius: 4px; background: #fff; color: inherit;
  line-height: 1; cursor: pointer;
}
.card-actions button:hover:not(:disabled) { background: #e8edf2; }
.card-actions button:disabled { opacity: .55; cursor: not-allowed; }
@media (max-width: 480px) {
  .card-actions { grid-column: 2 / -1; }
  .card-actions button { width: 32px; height: 32px; }
}
</style>
