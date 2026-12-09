<script setup lang="ts">
import CardSearch from "../components/CardSearch.vue"
import CardInfoDialog from '../components/CardInfoDialog.vue'
import CardSynergyPanel from '../components/CardSynergyPanel.vue'
import { useDeckSynergy } from '../synergy'
import FindSlotDialog from '../components/FindSlotDialog.vue'
import DeckCardGroup from '../components/DeckCardGroup.vue'
import { computed, nextTick, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { api, ApiError } from '../api'
import { dismissNotice, showNotice } from '../notices'
import type { CardInfo, SearchHit } from '../cards'
import { consumeImport, previewDeckEdit, type DeckCard, type DeckCardAction, type DeckCardPreview,
  type DeckDetail, type DeckWrite, type ImportResult } from '../decks'
import DeckColors from '../components/DeckColors.vue'
import ImportResultDialog from '../components/ImportResultDialog.vue'
import DeckSettingsDialog from '../components/DeckSettingsDialog.vue'
import DeckRecommendations from '../components/DeckRecommendations.vue'
import type { RecommendationKind, Recommendations } from '../recommendations'
import DeckPurifyDialog from '../components/DeckPurifyDialog.vue'
import type { PurificationAction } from '../purification'

const route = useRoute()
const deck = ref<DeckDetail | null>(null)
const savedDeck = ref<DeckDetail | null>(null)
const { counts, error: synergyError, summaryReady } = useDeckSynergy(savedDeck)
const loading = ref(true)
const error = ref('')
const notFound = ref(false)
const report = ref<ImportResult | null>(null)
const settingsOpen = ref(false)
const slotCard = ref<DeckCard | null>(null)
const purifyOpen = ref(false)
let latestRequest = 0
type ListName = DeckCard['list_name']
const SAVE_ERROR = 'Pakeitimo išsaugoti nepavyko, jis atšauktas. Bandykite dar kartą.'
const saving = ref(false)
const selectedCard = ref<{ card: DeckCardPreview; info?: CardInfo } | null>(null)
const cardSearch = ref<InstanceType<typeof CardSearch>>()
const recommendationKind = ref<RecommendationKind | null>(null)
const recommendations = ref<Recommendations | null>(null)
const recommendationsPending = ref(false)
const recommendationsError = ref('')
let latestRecommendationRequest = 0

const recommendationsMessage = computed(() => {
  if (!recommendations.value) return ''
  if (recommendations.value.message) return recommendations.value.message
  if (!recommendations.value.analyzable) return 'Kaladės analizei reikia bent vienos pagrindinės kortos.'
  if (recommendations.value.recommendations.length) return ''
  return recommendationKind.value === 'additions'
    ? 'Šiuo metu tinkamų kortų pasiūlyti nepavyko.'
    : 'Kaladėje nėra kortų, kurias būtų verta išimti.'
})

async function loadRecommendations(kind: RecommendationKind, refreshGraph = false) {
  if (!deck.value) return
  const endpoint = '/decks/' + deck.value.id
  const request = ++latestRecommendationRequest
  recommendationKind.value = kind
  recommendations.value = null
  recommendationsError.value = ''
  recommendationsPending.value = true
  try {
    if (refreshGraph) await summaryReady()
    if (request !== latestRecommendationRequest) return
    const result = await api<Recommendations>(endpoint + '/recommendations/' + kind)
    if (request === latestRecommendationRequest) recommendations.value = result
  } catch (cause) {
    if (request === latestRecommendationRequest && !(cause instanceof ApiError && cause.status === 401)) {
      recommendationsError.value = cause instanceof ApiError && cause.status === 404
        ? 'Rekomendacijos šiuo metu nepasiekiamos.'
        : 'Nepavyko gauti rekomendacijų. Bandykite dar kartą.'
    }
  } finally {
    if (request === latestRecommendationRequest) recommendationsPending.value = false
  }
}

async function showCardSuggestions() {
  selectedCard.value = null
  void loadRecommendations('additions')
  await nextTick()
  document.getElementById('recommendations-title')?.focus()
}

function closeRecommendations() {
  ++latestRecommendationRequest
  recommendationKind.value = null
}

function applyRecommendation(card: DeckCardPreview) {
  const kind = recommendationKind.value
  if (!kind || recommendationsPending.value) return
  void edit(card, 'main', kind === 'additions' ? 'add' : 'decrease')
}

function searchCard(hit: SearchHit): DeckCardPreview {
  return {
    oracle_id: hit.id, name: hit.name,
    mana_cost: hit.info?.mana_cost || hit.info?.faces[0]?.mana_cost || '',
    mana_value: hit.mana_value ?? null,
    is_land: hit.type.split('//')[0].split('—')[0].trim().split(/\s+/).includes('Land'),
  }
}

function openCard(card: DeckCardPreview, info?: CardInfo) {
  selectedCard.value = { card, info }
}

async function findSimilarCards(name: string) {
  purifyOpen.value = false
  slotCard.value = null
  await nextTick()
  cardSearch.value?.findSimilar(name)
}

// Kortos langas atidaromas virš rekomendacijų, išgryninimo ar vietos paieškos lango; juos uždarius
// niekas neprarandama, nes tų langų būsena lieka nepakitusi.
function openCardByName(name: string) {
  const row = deck.value?.cards?.find(card => card.name === name)
    ?? recommendations.value?.recommendations.find(item => item.card.name === name)?.card
  if (row) openCard(row)
}

function openCardById(oracleId: string) {
  const row = deck.value?.cards?.find(card => card.oracle_id === oracleId)
  openCard(row ?? { oracle_id: oracleId, name: null, mana_cost: null, mana_value: null, is_land: false })
}

function selectedQuantity(list: ListName) {
  return deck.value?.cards?.find(card => card.oracle_id === selectedCard.value?.card.oracle_id && card.list_name === list)?.quantity ?? 0
}

async function edit(card: DeckCardPreview, list_name: ListName, action: DeckCardAction) {
  const current = deck.value
  if (!current || saving.value || loading.value) return
  dismissNotice()
  const preview = previewDeckEdit(current, card, list_name, action)
  saving.value = true
  const request = ++latestRequest
  if (preview.card_count <= (current.main_card_limit ?? Infinity) || preview.card_count <= current.card_count) {
    deck.value = preview
  }
  try {
    const endpoint = '/decks/' + current.id + '/cards'
    const updated = await api<DeckDetail>(action === 'add' ? endpoint : endpoint + '/' + encodeURIComponent(card.oracle_id), {
      method: action === 'add' ? 'POST' : 'PATCH',
      body: JSON.stringify(action === 'add' ? { oracle_id: card.oracle_id, list_name, action } : { list_name, action }),
    })
    if (request === latestRequest) {
      deck.value = savedDeck.value = updated
      if (recommendationKind.value) void loadRecommendations(recommendationKind.value, true)
    }
  } catch (cause) {
    if (request === latestRequest) {
      deck.value = current
      if (!(cause instanceof ApiError && cause.status === 401)) {
        const message = cause instanceof ApiError && cause.status === 409 ? cause.message : SAVE_ERROR
        const dialog = document.querySelector<HTMLElement>('.card-info-dialog[open]')
        showNotice(message, route.path, 'error', dialog ?? undefined)
      }
    }
  } finally { saving.value = false }
}

// NI-20, AL-07: visos pažymėtų pagrindinių kortų kopijos išimamos arba perkeliamos į svarstomas viena
// užklausa; pakeitimas parodomas iš karto ir atšaukiamas, jei jo išsaugoti nepavyksta.
async function applyPurification(action: PurificationAction, oracleIds: string[]) {
  const current = deck.value
  if (!current || saving.value || loading.value || !oracleIds.length) return
  purifyOpen.value = false
  dismissNotice()
  let preview = current
  for (const id of oracleIds) {
    const card = current.cards?.find(row => row.oracle_id === id && row.list_name === 'main')
    if (card) preview = previewDeckEdit(preview, card, 'main', action)
  }
  saving.value = true
  const request = ++latestRequest
  deck.value = preview
  try {
    const updated = await api<DeckDetail>('/decks/' + current.id + '/cards', {
      method: 'PATCH', body: JSON.stringify({ action, oracle_ids: oracleIds }),
    })
    if (request === latestRequest) {
      deck.value = savedDeck.value = updated
      if (recommendationKind.value) void loadRecommendations(recommendationKind.value, true)
    }
  } catch (cause) {
    if (request === latestRequest) {
      deck.value = current
      if (!(cause instanceof ApiError && cause.status === 401)) showNotice(SAVE_ERROR, route.path, 'error')
    }
  } finally { saving.value = false }
}

function byCardName(left: DeckCard, right: DeckCard) {
  return (left.name ?? '').localeCompare(right.name ?? '', 'lt') || left.oracle_id.localeCompare(right.oracle_id)
}
const cards = computed(() => deck.value?.main_groups ? deck.value.cards : [...(deck.value?.cards ?? [])].sort(byCardName))
const maybeboard = computed(() => cards.value.filter(card => card.list_name === 'maybeboard'))
const maybeboardCount = computed(() => maybeboard.value.reduce((sum, card) => sum + card.quantity, 0))
const mainGroups = computed(() => {
  if (deck.value?.main_groups) {
    return deck.value.main_groups
  }
  const labels = ['0', '1', '2', '3', '4', '5', '6+', 'Nežinoma manos vertė', 'Žemės']
  const groups = labels.map(label => ({ label, count: 0, cards: [] as DeckCard[] }))
  for (const card of cards.value) {
    if (card.list_name !== 'main') continue
    const index = card.is_land ? 8 : card.mana_value == null ? 7 : Math.min(6, Math.floor(card.mana_value))
    groups[index].cards.push(card)
    groups[index].count += card.quantity
  }
  return groups.filter(group => group.count > 0)
})

function slotSaved(updated: DeckDetail) {
  if (deck.value?.id !== updated.id) return
  slotCard.value = null
  deck.value = savedDeck.value = updated
  if (recommendationKind.value) void loadRecommendations(recommendationKind.value, true)
}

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
    if (request === latestRequest) {
      deck.value = savedDeck.value = result
      if (recommendationKind.value) void loadRecommendations(recommendationKind.value, true)
    }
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
  deck.value = savedDeck.value = null
  report.value = consumeImport(Number(id))
  settingsOpen.value = false
  purifyOpen.value = false
  selectedCard.value = null
  slotCard.value = null
  closeRecommendations()
  void load()
}, { immediate: true })
</script>

<template>
  <section class="content-area deck-editor" :aria-busy="loading" aria-label="Kaladės redaktorius">
    <CardSearch v-if="deck" ref="cardSearch" editor @select="card => openCard(searchCard(card), card.info)">
      <template #actions="{ card }">
        <button class="button" :disabled="saving || loading" @click="edit(searchCard(card), 'main', 'add')">+ Pagrindinis</button>
        <button class="button" :disabled="saving || loading" @click="edit(searchCard(card), 'maybeboard', 'add')">+ Svarstomos</button>
      </template>
    </CardSearch>
    <RouterLink class="button editor-back" to="/mano-kalades">
      <span aria-hidden="true">←</span> Mano kaladės
    </RouterLink>
    <p v-if="loading && !deck" class="muted" role="status">Kraunama kaladė…</p>
    <p v-else-if="notFound" class="muted" role="status">Kaladė nerasta.</p>
    <div v-else-if="error && !deck" class="load-error">
      <p class="error-banner" role="alert">{{ error }}</p>
      <button class="button" @click="load">Bandyti dar kartą</button>
    </div>
    <template v-else-if="deck">
      <CardInfoDialog v-if="selectedCard" :key="selectedCard.card.oracle_id" :card-id="selectedCard.card.oracle_id"
        :initial="selectedCard.info" editor @close="selectedCard = null"
        @similar="findSimilarCards">
        <div class="card-info-list-actions">
          <div class="card-info-list-action" role="group" aria-label="Pagrindinių kortų kiekis">
            <span>Pagrindinės</span>
            <div class="card-info-quantity">
              <button class="button" :disabled="saving || loading" aria-label="+ Pagrindinis" type="button"
                @click="edit(selectedCard.card, 'main', 'add')">+</button>
              <span aria-label="Kiekis pagrindinių kortų sąraše">{{ selectedQuantity('main') }}</span>
              <button class="button" aria-label="Sumažinti pagrindinių kortų kiekį" :disabled="saving || loading || !selectedQuantity('main')" type="button"
                @click="edit(selectedCard.card, 'main', 'decrease')">−</button>
            </div>
          </div>
          <div class="card-info-list-action" role="group" aria-label="Svarstomų kortų kiekis">
            <span>Svarstomos</span>
            <div class="card-info-quantity">
              <button class="button" :disabled="saving || loading" aria-label="+ Svarstomos" type="button"
                @click="edit(selectedCard.card, 'maybeboard', 'add')">+</button>
              <span aria-label="Kiekis svarstomų kortų sąraše">{{ selectedQuantity('maybeboard') }}</span>
              <button class="button" aria-label="Sumažinti svarstomų kortų kiekį" :disabled="saving || loading || !selectedQuantity('maybeboard')" type="button"
                @click="edit(selectedCard.card, 'maybeboard', 'decrease')">−</button>
            </div>
          </div>
        </div>
        <template #analysis>
          <CardSynergyPanel v-if="savedDeck" :deck="savedDeck" :card-id="selectedCard.card.oracle_id"
            @suggest="showCardSuggestions" @open="openCardById" />
        </template>
      </CardInfoDialog>
      <FindSlotDialog v-if="slotCard" :deck-id="deck.id" :card="slotCard" @close="slotCard = null" @saved="slotSaved"
        @open="openCardById" />
      <ImportResultDialog v-if="report && (report.unrecognized_lines.length || report.moved_to_maybeboard)" :deck-id="deck.id" :deck-name="deck.name" :result="report" @close="report = null" @updated="imported" />
      <DeckPurifyDialog v-if="purifyOpen" :deck="deck" :saving="saving || loading"
        @close="purifyOpen = false" @apply="applyPurification" @open="openCardById" />
      <DeckSettingsDialog v-if="settingsOpen" :deck="deck" @close="settingsOpen = false" @saved="settingsSaved" />
      <div class="editor-columns" :class="{ 'with-recommendations': recommendationKind }">
        <div class="editor-content">
          <header class="editor-heading">
            <div>
              <h1>{{ deck.name }}</h1>
              <div class="editor-summary">
                <DeckColors v-if="deck.card_count" :colors="deck.colors" :known="deck.colors_known" :card-count="deck.card_count" />
                <p class="muted">Kortų: <strong>{{ deck.card_count }}</strong></p>
              </div>
            </div>
            <button class="button" :disabled="loading || saving" @click="settingsOpen = true">Nustatymai</button>
          </header>
          <div class="recommendation-actions">
            <button class="button ai-button" type="button" :aria-expanded="recommendationKind === 'additions'"
              :aria-controls="recommendationKind ? 'deck-recommendations' : undefined"
              @click="loadRecommendations('additions')"><span aria-hidden="true">✦</span> Siūlyti kortas</button>
            <button class="button ai-button" type="button" :aria-expanded="recommendationKind === 'removals'"
              :aria-controls="recommendationKind ? 'deck-recommendations' : undefined"
              @click="loadRecommendations('removals')"><span aria-hidden="true">✦</span> Siūlyti šalinimus</button>
            <button class="button ai-button" type="button" aria-haspopup="dialog"
              @click="selectedCard = null; purifyOpen = true"><span aria-hidden="true">✦</span> Išgryninti kaladę</button>
          </div>
          <p v-if="error" class="error-banner" role="alert">{{ error }} <button class="button" :disabled="saving" @click="load">Bandyti dar kartą</button></p>
          <p v-if="synergyError" class="muted" role="status">{{ synergyError }}</p>
          <div class="deck-composition">
            <section class="editor-main">
              <h2>Pagrindinės kortos</h2>
              <p v-if="!loading && !error && mainGroups.length === 0" class="editor-empty muted">
                {{ cards.length === 0 ? 'Kaladėje dar nėra kortų.' : 'Pagrindinių kortų dar nėra.' }}
                Ieškokite kortų arba importuokite kortų sąrašą.
              </p>
              <div v-if="mainGroups.length" class="editor-mana-groups">
                <DeckCardGroup :counts="counts" v-for="group in mainGroups" :key="group.label" v-bind="group"
                  :disabled="saving || loading" @open="card => openCard(card)"
                  @edit="(card, action) => edit(card, card.list_name, action)" />
              </div>
            </section>
            <DeckCardGroup :counts="counts" label="Svarstomos kortos" :count="maybeboardCount" :cards="maybeboard"
              :disabled="saving || loading" maybeboard @find-slot="slotCard = $event" @open="card => openCard(card)"
              @edit="(card, action) => edit(card, card.list_name, action)" />
          </div>
        </div>
        <DeckRecommendations v-if="recommendationKind" :kind="recommendationKind"
          :items="recommendations?.recommendations ?? []" :pending="recommendationsPending"
          :saving="saving || loading" :message="recommendationsMessage" :error="recommendationsError"
          @close="closeRecommendations" @retry="loadRecommendations(recommendationKind)"
          @apply="applyRecommendation" @open="card => openCard(card)" @open-name="openCardByName" />
      </div>
    </template>
  </section>
</template>

<style scoped>
.deck-editor { max-width: 1800px; padding: 28px clamp(16px, 3.4vw, 64px) 48px; }
.editor-back { gap: 8px; margin-bottom: 20px; }
.editor-heading { display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 16px; margin-bottom: 24px; }
.editor-heading h1 { font-size: clamp(26px, 3vw, 34px); line-height: 1.15; }
.editor-summary { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-top: 8px; }
.editor-summary p { margin: 0; }
.recommendation-actions { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 20px; }
.button.ai-button { gap: 6px; color: #781ba1; border-color: #781ba1; }
.ai-button[aria-expanded="true"] { background: #f5eafa; }
.editor-columns { display: grid; align-items: start; gap: 24px; }
.editor-content { min-width: 0; }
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
@media (min-width: 1050px) {
  .with-recommendations { grid-template-columns: minmax(0, 1fr) minmax(285px, 27%); }
  .with-recommendations .editor-mana-groups { grid-template-columns: repeat(auto-fit, minmax(min(100%, 290px), 1fr)); }
}
.card-info-list-actions { display: flex; flex-wrap: wrap; gap: 12px 20px; margin-bottom: 18px; }
.card-info-list-action, .card-info-quantity { display: flex; align-items: center; gap: 6px; }
.card-info-list-action { flex-wrap: wrap; gap: 6px 12px; }
.card-info-quantity .button { min-width: 34px; min-height: 34px; padding: 3px 8px; }
.card-info-quantity span { min-width: 38px; padding: 4px 8px; text-align: center; border: 1px solid #cbd5e1; border-radius: 6px; font-weight: 650; }
</style>
