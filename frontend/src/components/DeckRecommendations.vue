<script setup lang="ts">
import { ref } from 'vue'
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
defineEmits<{
  close: []; retry: []; apply: [card: DeckCardPreview]; open: [card: DeckCardPreview]; openName: [name: string]
}>()

// Ilgi „Įgalina“ / „Įgalinama“ sąrašai rodomi tik paspaudus mygtuką, kad kortelės būtų trumpos.
const expanded = ref(new Set<string>())
function toggle(id: string) {
  const next = new Set(expanded.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  expanded.value = next
}
// Serveris manos ryšius žymi priesaga „ (mana)“; pavadinimas be jos atidaro kortos langą.
function related(names?: string[]) {
  return (names ?? []).map(label => {
    const mana = label.endsWith(' (mana)')
    return { name: mana ? label.slice(0, -' (mana)'.length) : label, mana }
  })
}
const hasLinks = (item: Recommendation) => !!(item.enables?.length || item.enabled_by?.length)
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
        <img v-if="item.image" class="card-image" :src="item.image" :alt="item.card.name ?? ''" width="488" height="680"
          loading="lazy">
        <div class="recommendation-body">
        <div class="card-heading">
          <h3><button class="card-name-link" type="button" title="Atidaryti kortos informaciją"
            @click="$emit('open', item.card)">{{ item.card.name ?? item.card.oracle_id }}</button></h3>
          <ManaCost v-if="item.card.mana_cost" :cost="item.card.mana_cost" />
        </div>
        <p v-if="item.reason">{{ item.reason }}</p>
        <p v-else-if="hasLinks(item)">Įgalina {{ item.enables?.length ?? 0 }}, įgalinama
          {{ item.enabled_by?.length ?? 0 }} kaladės kortų.</p>
        <div v-if="hasLinks(item) && expanded.has(item.card.oracle_id)" :id="'links-' + item.card.oracle_id"
          class="links">
          <p v-for="row in [{ title: 'Įgalina', cards: related(item.enables) },
            { title: 'Įgalinama', cards: related(item.enabled_by) }]" :key="row.title">
            <strong>{{ row.title }}:</strong>
            <template v-if="!row.cards.length"> —</template>
            <template v-for="(card, index) in row.cards" :key="index">{{ ' ' }}<button class="card-name-link related-link"
              type="button" title="Atidaryti kortos informaciją" @click="$emit('openName', card.name)">{{ card.name
              }}</button><template v-if="card.mana"> (mana)</template><template v-if="index < row.cards.length - 1">,</template></template>
          </p>
        </div>
        <div class="item-actions">
          <button class="button button-primary" type="button" :disabled="saving" @click="$emit('apply', item.card)">
            {{ kind === 'additions' ? 'Pridėti' : 'Išimti' }}
          </button>
          <button v-if="hasLinks(item)" class="button" type="button"
            :aria-expanded="expanded.has(item.card.oracle_id)" :aria-controls="'links-' + item.card.oracle_id"
            @click="toggle(item.card.oracle_id)">
            {{ expanded.has(item.card.oracle_id) ? 'Slėpti ryšius' : 'Rodyti ryšius' }}
          </button>
        </div>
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
h3 { font-size: 18px; line-height: 1.3; margin: 0; }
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
/* Paveikslėlis virš teksto ir pakankamai didelis, kad kortos tekstą būtų galima perskaityti. */
li.with-image { gap: 12px; }
.card-image {
  display: block;
  width: 100%;
  max-width: 290px;
  height: auto;
  margin: 0 auto;
  aspect-ratio: 488 / 680;
  object-fit: contain;
  border-radius: 12px;
}
@media (max-width: 620px) {
  .card-image { max-width: 220px; }
}
.recommendation-body { display: flex; flex-direction: column; min-height: 116px; min-width: 0; }
li p { margin: 0 0 8px; color: #475569; font-size: 15px; line-height: 1.4; }
.links { margin-bottom: 4px; }
.related-link { font-weight: 400; color: #1e3a8a; }
.item-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: auto; }
.item-actions .button-primary { min-width: 112px; }
</style>
