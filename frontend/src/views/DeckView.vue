<script setup lang="ts">
import CardSearch from "../components/CardSearch.vue"
import CardInfoDialog from '../components/CardInfoDialog.vue'
import DeckCardGroup from '../components/DeckCardGroup.vue'
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { api, ApiError } from '../api'
import type { CardInfo } from '../cards'
import { consumeImport, type DeckCard, type DeckDetail, type DeckWrite, type ImportResult } from '../decks'
import DeckColors from '../components/DeckColors.vue'
import ImportResultDialog from '../components/ImportResultDialog.vue'
import DeckSettingsDialog from '../components/DeckSettingsDialog.vue'

const route = useRoute()
const deck = ref<DeckDetail | null>(null)
const loading = ref(true)
const error = ref('')
const notFound = ref(false)
const report = ref<ImportResult | null>(null)
const settingsOpen = ref(false)
let latestRequest = 0
type ListName = DeckCard['list_name']
type Action = 'add' | 'decrease' | 'remove' | 'move'
const saving = ref(false)
const editError = ref('')
const selectedCard = ref<{ id: string; info?: CardInfo } | null>(null)

function openCard(id: string, info?: CardInfo) {
  editError.value = ''
  selectedCard.value = { id, info }
}

function selectedQuantity(list: ListName) {
  return deck.value?.cards?.find(card => card.oracle_id === selectedCard.value?.id && card.list_name === list)?.quantity ?? 0
}

async function edit(oracle_id: string, list_name: ListName, action: Action) {
  const current = deck.value
  if (!current || saving.value || loading.value) return
  saving.value = true
  editError.value = ''
  const request = ++latestRequest
  try {
    const updated = await api<DeckDetail>('/decks/' + current.id + '/cards', {
      method: 'POST', body: JSON.stringify({ oracle_id, list_name, action }),
    })
    if (request === latestRequest) deck.value = updated
  } catch (cause) {
    if (request === latestRequest) editError.value = cause instanceof ApiError && cause.status === 422
      ? cause.message : 'Pakeitimo išsaugoti nepavyko, jis atšauktas. Bandykite dar kartą.'
  } finally { saving.value = false }
}

const cards = computed(() => [...(deck.value?.cards ?? [])].sort(
  (left, right) => (left.name ?? '').localeCompare(right.name ?? '', 'lt') ||
    left.oracle_id.localeCompare(right.oracle_id),
))
const maybeboard = computed(() => cards.value.filter(card => card.list_name === 'maybeboard'))
const maybeboardCount = computed(() => maybeboard.value.reduce((sum, card) => sum + card.quantity, 0))
const mainGroups = computed(() => {
  const labels = ['0', '1', '2', '3', '4', '5', '6+', 'Žemės', 'Nežinoma manos vertė']
  const groups = labels.map(label => ({ label, count: 0, cards: [] as DeckCard[] }))
  for (const card of cards.value) {
    if (card.list_name !== 'main') continue
    const index = card.is_land ? 7 : card.mana_value == null ? 8 : Math.min(6, Math.floor(card.mana_value))
    groups[index].cards.push(card)
    groups[index].count += card.quantity
  }
  return groups.filter(group => group.count > 0)
})

function settingsSaved(result: DeckWrite) {
  settingsOpen.value = false
  imported(result)
}

function imported(result: DeckWrite) {
  if (deck.value?.id !== result.deck.id) return
  deck.value = { ...deck.value, ...result.deck }
  report.value = result.import_result
  void load()
}

async function load() {
  const request = ++latestRequest
  loading.value = true
  error.value = ''
  notFound.value = false
  try {
    const result = await api<DeckDetail>(`/decks/${encodeURIComponent(String(route.params.id))}`)
    if (request === latestRequest) deck.value = result
  } catch (cause) {
    if (request !== latestRequest) return
    if (cause instanceof ApiError && cause.status === 404) {
      deck.value = null
      notFound.value = true
    }
    else if (!(cause instanceof ApiError && cause.status === 401)) {
      error.value = cause instanceof Error ? cause.message : 'Nepavyko atidaryti kaladės. Bandykite dar kartą.'
    }
  } finally {
    if (request === latestRequest) loading.value = false
  }
}

watch(() => route.params.id, (id) => {
  if (typeof id !== 'string') return
  deck.value = null
  report.value = consumeImport(Number(id))
  settingsOpen.value = false
  selectedCard.value = null
  void load()
}, { immediate: true })
</script>

<template>
  <section class="content-area deck-editor" :aria-busy="loading" aria-label="Kaladės redaktorius">
    <RouterLink class="back-link" to="/mano-kalades">Mano kaladės</RouterLink>
    <p v-if="loading && !deck" class="muted" role="status">Kraunama kaladė…</p>
    <h1 v-else-if="notFound">Kaladė nerasta</h1>
    <div v-else-if="error && !deck" class="load-error">
      <p class="error-banner" role="alert">{{ error }}</p>
      <button class="button" @click="load">Bandyti dar kartą</button>
    </div>
    <template v-else-if="deck">
      <CardSearch class="editor-search" editor @select="card => openCard(card.id, card.info)">
        <template #actions="{ card }">
          <button class="button" :disabled="saving || loading" @click="edit(card.id, 'main', 'add')">+ Pagrindinis</button>
          <button class="button" :disabled="saving || loading" @click="edit(card.id, 'maybeboard', 'add')">+ Svarstomos</button>
        </template>
      </CardSearch>
      <p v-if="editError && !selectedCard" role="alert" class="error-banner">{{ editError }}</p>
      <CardInfoDialog v-if="selectedCard" :key="selectedCard.id" :card-id="selectedCard.id"
        :initial="selectedCard.info" editor @close="selectedCard = null">
        <div class="card-info-list-actions">
          <div>
            <button class="button" :disabled="saving || loading" @click="edit(selectedCard.id, 'main', 'add')">+ Pagrindinis</button>
            <span aria-label="Kiekis pagrindinių kortų sąraše">{{ selectedQuantity('main') }}</span>
            <button class="button" aria-label="Sumažinti pagrindinių kortų kiekį" :disabled="saving || loading || !selectedQuantity('main')"
              @click="edit(selectedCard.id, 'main', 'decrease')">−</button>
          </div>
          <div>
            <button class="button" :disabled="saving || loading" @click="edit(selectedCard.id, 'maybeboard', 'add')">+ Svarstomos</button>
            <span aria-label="Kiekis svarstomų kortų sąraše">{{ selectedQuantity('maybeboard') }}</span>
            <button class="button" aria-label="Sumažinti svarstomų kortų kiekį" :disabled="saving || loading || !selectedQuantity('maybeboard')"
              @click="edit(selectedCard.id, 'maybeboard', 'decrease')">−</button>
          </div>
        </div>
        <p v-if="editError" role="alert" class="error-banner">{{ editError }}</p>
      </CardInfoDialog>
      <ImportResultDialog v-if="report && (report.unrecognized_lines.length || report.skipped_main)" :deck-id="deck.id" :deck-name="deck.name" :result="report" @close="report = null" @updated="imported" />
      <DeckSettingsDialog v-if="settingsOpen" :deck="deck" @close="settingsOpen = false" @saved="settingsSaved" />
      <header class="editor-heading">
        <div>
          <h1>{{ deck.name }}</h1>
          <div class="editor-summary">
            <DeckColors v-if="deck.card_count" :colors="deck.colors" :known="deck.colors_known" :card-count="deck.card_count" />
            <p class="muted">Kortų: <strong>{{ deck.card_count }}</strong></p>
          </div>
        </div>
        <button class="button" :disabled="loading" @click="settingsOpen = true">Nustatymai</button>
      </header>
      <p v-if="error" class="error-banner" role="alert">{{ error }} <button class="button" @click="load">Bandyti dar kartą</button></p>
      <div class="deck-composition">
        <section class="editor-main">
          <h2>Pagrindinės kortos</h2>
          <p v-if="!loading && !error && mainGroups.length === 0" class="editor-empty muted">
            {{ cards.length === 0 ? 'Kaladėje dar nėra kortų.' : 'Pagrindinių kortų dar nėra.' }}
            Ieškokite kortų arba importuokite kortų sąrašą.
          </p>
          <div v-if="mainGroups.length" class="editor-mana-groups">
            <DeckCardGroup v-for="group in mainGroups" :key="group.label" v-bind="group"
              :disabled="saving || loading" @open="card => openCard(card.oracle_id)"
              @edit="(card, action) => edit(card.oracle_id, card.list_name, action)" />
          </div>
        </section>
        <DeckCardGroup label="Svarstomos kortos" :count="maybeboardCount" :cards="maybeboard"
          :disabled="saving || loading" maybeboard @open="card => openCard(card.oracle_id)"
          @edit="(card, action) => edit(card.oracle_id, card.list_name, action)" />
      </div>
    </template>
  </section>
</template>

<style scoped>
.deck-editor { max-width: 1800px; padding: 28px clamp(16px, 3.4vw, 64px) 48px; }
.editor-search { padding: 16px; margin-bottom: 24px; border-radius: 8px; background: #e8edf2; }
.editor-heading { display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 16px; margin-bottom: 24px; }
.editor-heading h1 { font-size: clamp(26px, 3vw, 34px); line-height: 1.15; }
.editor-summary { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-top: 8px; }
.editor-summary p { margin: 0; }
.deck-composition { display: grid; align-items: start; gap: 20px; }
.editor-main { min-width: 0; }
.editor-main > h2 { margin: 0 0 12px; font-size: 19px; }
.editor-mana-groups { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 290px), 1fr)); gap: 20px 14px; align-items: start; }
.editor-empty { margin: 0; padding: 16px; border: 1px dashed #cbd5e1; border-radius: 8px; background: #fff; }
@media (min-width: 900px) {
  .deck-composition { grid-template-columns: minmax(0, 1fr) minmax(290px, 25%); column-gap: clamp(20px, 2.5vw, 42px); }
  .deck-composition > .maybeboard-panel { margin-top: 41px; }
}
@media (min-width: 1440px) {
  .editor-mana-groups { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
.card-info-list-actions { display: flex; flex-wrap: wrap; gap: 12px 24px; margin-bottom: 18px; }
.card-info-list-actions div { display: flex; align-items: center; gap: 8px; }
</style>
