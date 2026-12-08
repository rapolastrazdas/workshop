<script setup lang="ts">
import ManaCost from './ManaCost.vue'
import type { DeckCardPreview } from '../decks'
import type { Recommendation, RecommendationKind } from '../recommendations'

defineProps<{
  kind: RecommendationKind
  items: Recommendation[]
  pending: boolean
  saving: boolean
  message: string
  error: string
}>()
defineEmits<{ close: []; retry: []; apply: [card: DeckCardPreview] }>()
</script>

<template>
  <aside id="deck-recommendations" class="recommendations" aria-labelledby="recommendations-title"
    aria-describedby="recommendations-description">
    <header>
      <h2 id="recommendations-title" tabindex="-1">
        <span class="ai-icon" aria-hidden="true">✦</span>
        {{ kind === 'additions' ? 'Siūlomos kortos' : 'Siūlomi šalinimai' }}
      </h2>
      <button class="dialog-close" type="button" aria-label="Uždaryti rekomendacijas" @click="$emit('close')">×</button>
    </header>
    <p id="recommendations-description" class="description">{{ kind === 'additions'
      ? 'Kortos, kurios įgalina daugiausia jūsų kaladės kortų. Rodomos tik kaladės spalvų kortos.'
      : 'Pirmiausia rodomos atsietos kortos. Žemės kortos nesiūlomos.' }}</p>
    <p v-if="pending" class="muted" role="status">Ieškoma rekomendacijų…</p>
    <div v-else-if="error">
      <p class="error-banner" role="alert">{{ error }}</p>
      <button class="button" type="button" @click="$emit('retry')">Bandyti dar kartą</button>
    </div>
    <p v-else-if="message" class="muted" role="status">{{ message }}</p>
    <ul v-else class="recommendation-list">
      <li v-for="item in items" :key="item.card.oracle_id" :class="{ 'with-image': item.image }">
        <img v-if="item.image" class="card-image" :src="item.image" :alt="item.card.name ?? ''" width="96" loading="lazy">
        <div class="recommendation-body">
        <div class="card-heading">
          <h3>{{ item.card.name ?? item.card.oracle_id }}</h3>
          <ManaCost v-if="item.card.mana_cost" :cost="item.card.mana_cost" />
        </div>
        <p v-if="item.reason">{{ item.reason }}</p>
        <template v-if="item.enables && item.enabled_by">
          <p><strong>Įgalina:</strong> {{ item.enables.join(', ') || '—' }}</p>
          <p><strong>Įgalinama:</strong> {{ item.enabled_by.join(', ') || '—' }}</p>
        </template>
        <button class="button button-primary" type="button" :disabled="saving" @click="$emit('apply', item.card)">
          {{ kind === 'additions' ? 'Pridėti' : 'Išimti' }}
        </button>
        </div>
      </li>
    </ul>
  </aside>
</template>

<style scoped>
.recommendations {
  min-width: 0;
  padding: clamp(14px, 1.6vw, 24px);
  border: 1px solid #cbd5e1;
  background: #fff;
  overflow-wrap: anywhere;
}
header, .card-heading { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; }
header { align-items: center; }
h2 { font-size: clamp(20px, 1.65vw, 24px); line-height: 1.2; margin: 0; }
h3 { font-size: 17px; line-height: 1.3; margin: 0; }
.ai-icon { color: #781ba1; }
.description { margin: 16px 0; color: #475569; font-size: 14px; line-height: 1.4; }
.recommendation-list { display: grid; gap: 12px; list-style: none; padding: 0; margin: 0; }
li {
  display: flex;
  flex-direction: column;
  min-height: 144px;
  padding: 14px;
  border: 1px solid #dce1e6;
  border-radius: 10px;
  background: #f5f6f8;
}
.card-heading { margin-bottom: 12px; }
.card-heading .mana-cost { flex-shrink: 0; max-width: 45%; }
li.with-image { display: grid; grid-template-columns: 96px minmax(0, 1fr); gap: 12px; align-items: start; }
.card-image { display: block; width: 96px; height: auto; aspect-ratio: 488 / 680; object-fit: contain; border-radius: 5px; }
.recommendation-body { display: flex; flex-direction: column; min-height: 116px; min-width: 0; }
li p { margin: 0 0 8px; color: #475569; font-size: 14px; line-height: 1.4; }
li button { align-self: flex-start; min-width: 112px; margin-top: auto; }
</style>
