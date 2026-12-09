<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, ApiError } from '../api'
import type { DeckDetail } from '../decks'
import type { CardSynergy } from '../synergy'
import ManaCost from './ManaCost.vue'

const props = defineProps<{ deck: DeckDetail; cardId: string }>()
defineEmits<{ suggest: []; open: [oracleId: string] }>()
const detail = ref<CardSynergy | null>(null)
const message = ref('')
const retry = ref(0)
const mainCards = computed(() => new Map(props.deck.cards
  .filter(card => card.list_name === 'main')
  .map(card => [card.oracle_id, card])))
const sections = computed(() => {
  const analysis = detail.value
  if (!analysis) return []
  return [
    { title: 'Įgalina', count: analysis.enables_count, links: analysis.enables },
    { title: 'Įgalinama', count: analysis.enabled_by_count, links: analysis.enabled_by },
  ].map(section => ({
    ...section,
    cards: section.links.map(link => ({ ...link, deckCard: mainCards.value.get(link.oracle_id) })),
  }))
})
const missingEnablers = computed(() => detail.value && detail.value.enabled_by_count === 0 &&
  detail.value.abilities.some(ability => ability.needs_other_cards && !ability.works))

function abilityLabel(text: string, fallback = 'Gebėjimo tekstas nepateiktas') {
  return text.trim() ? `„${text}“` : fallback
}

watch(() => [props.deck, props.cardId, retry.value], async (_, __, cleanup) => {
  const controller = new AbortController()
  cleanup(() => controller.abort())
  detail.value = null
  message.value = ''
  try {
    const card = await api<CardSynergy>('/decks/' + props.deck.id + '/synergy/cards/' +
      encodeURIComponent(props.cardId), { signal: controller.signal })
    if (!controller.signal.aborted) detail.value = card
  } catch (cause) {
    if (!controller.signal.aborted) message.value = cause instanceof ApiError && cause.status === 404
      ? 'Šios kortos sąveikų duomenų nėra.' : 'Kortų sąveikų analizė šiuo metu nepasiekiama.'
  }
}, { immediate: true })
</script>

<template>
  <section class="synergy" aria-label="Kortų sąveikos">
    <p v-if="message" role="status">{{ message }} <button type="button" class="button" @click="retry++">Bandyti dar kartą</button></p>
    <p v-else-if="!detail" role="status">Kraunamos kortos sąveikos…</p>
    <p v-else-if="detail.status === 'unknown'">Šios kortos sąveikų duomenų nėra.</p>
    <template v-else>
      <p v-if="detail.status === 'isolated'">Ši korta nesąveikauja su kitomis kaladės kortomis.</p>
      <p v-if="detail.status === 'self_sufficient'">Ši korta veikia savarankiškai.</p>
      <p v-if="missingEnablers">Kaladėje nėra šią kortą įgalinančių kortų.
        <a href="#deck-recommendations" @click.prevent="$emit('suggest')">Siūlyti kortas</a>
      </p>
      <ul v-if="detail.abilities.length > 1">
        <li v-for="(ability, index) in detail.abilities" :key="index">
          {{ abilityLabel(ability.ability_text) }} –
          {{ !ability.needs_other_cards ? 'veikia savarankiškai.' : ability.works
            ? 'reikia kitų kortų ir kaladėje jų yra.' : 'reikia kitų kortų ir kaladėje jų trūksta.' }}
        </li>
      </ul>
      <section v-for="section in sections" :key="section.title" :aria-label="section.title">
        <h3>{{ section.title }} ({{ section.count }})</h3>
        <p v-if="!section.cards.length" class="muted">Susijusių kortų nėra.</p>
        <ul v-else>
          <li v-for="card in section.cards" :key="card.oracle_id">
            <div class="related-card">
              <span v-if="card.deckCard">{{ card.deckCard.quantity }}×</span>
              <strong><button class="card-name-link" type="button" title="Atidaryti kortos informaciją"
                @click="$emit('open', card.oracle_id)">{{ card.deckCard?.name || 'Nežinoma korta' }}</button></strong>
              <ManaCost v-if="card.deckCard?.mana_cost" :cost="card.deckCard.mana_cost" />
              <span v-if="card.mana">· mana</span>
            </div>
            <div v-for="(pair, index) in card.pairs" :key="index">
              {{ abilityLabel(pair.source_ability, pair.source_is_body ? 'Kortos savybės' : undefined) }} →
              {{ pair.target_is_casting_cost ? 'Kortos manos kaina' : abilityLabel(pair.target_ability) }}<span v-if="pair.mana && !card.mana"> · mana</span>
            </div>
          </li>
        </ul>
      </section>
    </template>
  </section>
</template>

<style scoped>
.synergy { min-width: 0; overflow-wrap: anywhere; }
.synergy ul { padding-inline-start: 1.3em; }
.synergy li + li { margin-top: .5em; }
.related-card { display: flex; flex-wrap: wrap; align-items: baseline; gap: .125rem .375rem; }
</style>
