<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, ApiError } from '../api'
import { defaultSearchMode, fitQuery, isSearchMode, searchModes, type SearchHit, type SearchMode } from '../cards'
import CardInfoDialog from './CardInfoDialog.vue'
import { showNotice } from '../notices'
const props = defineProps<{ collapsible?: boolean; editor?: boolean }>()
const emit = defineEmits<{ select: [card: SearchHit] }>()
const selected = ref<SearchHit | null>(null)
// PJ-06: pasirinktas režimas išlaikomas, kol neuždarytas naršyklės skirtukas.
const storedMode = sessionStorage.getItem('workshop.search.mode')
const mode = ref<SearchMode>(isSearchMode(storedMode) && searchModes[storedMode].available ? storedMode : defaultSearchMode)
const modeOptions = (Object.keys(searchModes) as SearchMode[]).map(id => ({ id, ...searchModes[id] }))
const current = computed(() => searchModes[mode.value])
let submittedMode: SearchMode = mode.value
const query = ref('')
const searchInput = ref<HTMLInputElement>()
const cards = ref<SearchHit[]>([])
const total = ref(0)
const hidden = ref(Boolean(props.collapsible && sessionStorage.getItem('workshop.search.hidden') === 'true'))
const more = ref(false)
const estimated = ref(false)
const busy = ref(false)
const message = ref('')
const submitted = ref('')
let page = 0
let activeRequest: AbortController | null = null
const remaining = computed(() => Math.max(0, total.value - cards.value.length))
function selectMode(next: SearchMode) {
  if (next === mode.value || !searchModes[next].available) return
  mode.value = next
  sessionStorage.setItem('workshop.search.mode', next)
  query.value = fitQuery(query.value, next)
  resetResults()
  searchInput.value?.focus()
}
watch(hidden, value => {
  if (props.collapsible) sessionStorage.setItem('workshop.search.hidden', String(value))
})
function openCard(card: SearchHit) {
  if (props.editor) emit('select', card)
  else selected.value = card
}

function resetResults() {
  activeRequest?.abort()
  activeRequest = null
  busy.value = false
  submitted.value = ''
  page = 0
  cards.value = []
  total.value = 0
  more.value = false
  estimated.value = false
  message.value = ''
}

onBeforeUnmount(() => activeRequest?.abort())

// „Rasti panašias“ kortos informacijos lange (NI-15.1): režimas „Panašios kortos“ ir kortos pavadinimas.
function findSimilar(name: string) {
  selected.value = null
  mode.value = 'similar'
  sessionStorage.setItem('workshop.search.mode', 'similar')
  query.value = fitQuery(name, 'similar')
  hidden.value = false
  searchInput.value?.focus()
  void run(false)
}

defineExpose({ findSimilar })

function clearSearch() {
  query.value = ''
  resetResults()
  searchInput.value?.focus()
}

function clearEmptySearch(event: KeyboardEvent) {
  if (event.isComposing || query.value.trim()) return
  event.preventDefault()
  clearSearch()
}

async function run(append: boolean) {
  const text = query.value.trim()
  if (!append && !text) {
    resetResults()
    return
  }
  if (busy.value && append) return
  if (!append) {
    resetResults()
    submitted.value = text
    submittedMode = mode.value
  }
  message.value = ''
  if (!submitted.value) return
  const controller = new AbortController()
  activeRequest = controller
  busy.value = true
  try {
    const result = await api<{ cards: SearchHit[]; total: number; more?: boolean; total_is_estimate?: boolean }>(
      '/cards/search?mode=' + submittedMode + '&q=' + encodeURIComponent(submitted.value) + '&page=' + (page + 1),
      { signal: controller.signal }, false)
    if (controller.signal.aborted) return
    page++
    cards.value.push(...result.cards)
    total.value = result.total
    more.value = result.more ?? remaining.value > 0
    estimated.value = result.total_is_estimate ?? false
    if (!total.value && !more.value) message.value = 'Kortų nerasta.'
  } catch (error) {
    if (!controller.signal.aborted) {
      if (error instanceof ApiError && [400, 429].includes(error.status)) message.value = error.message
      else showNotice('Kortų paieška laikinai neveikia. Bandykite vėliau.', undefined, 'error')
    }
  } finally {
    if (activeRequest === controller) {
      activeRequest = null
      busy.value = false
    }
  }
}
</script>
<template>
  <section class="card-search" aria-label="Kortų paieška" :aria-busy="busy">
    <div class="search-bar">
      <form class="search-form" @submit.prevent="run(false)">
        <button class="button search-submit" type="submit" aria-label="Ieškoti"
          :disabled="busy || !query.trim()">
          <span class="search-icon" aria-hidden="true"></span>
        </button>
        <div class="search-input">
          <input ref="searchInput" v-model="query" :maxlength="current.maxLength" type="search"
            :aria-label="'Kortų paieška (' + current.label + ')'" :placeholder="current.placeholder"
            @keydown.enter="clearEmptySearch">
          <button v-if="query || submitted" type="button" class="search-clear" aria-label="Išvalyti paiešką"

            title="Išvalyti paiešką" @click="clearSearch">×</button>
          <div class="search-modes" role="group" aria-label="Paieškos režimas">
            <button v-for="option in modeOptions" :key="option.id" type="button" class="search-mode"
              :class="{ ai: option.ai, active: option.id === mode }" :aria-pressed="option.id === mode"
              :disabled="!option.available"
              :title="option.available ? undefined : 'Panašių kortų paieška dar neprieinama'"
              @click="selectMode(option.id)"><span v-if="option.ai" aria-hidden="true">✦</span>{{ option.label }}</button>
          </div>
        </div>
      </form>
      <button v-if="collapsible && total" type="button" class="button search-toggle" :aria-expanded="!hidden"
        @click="hidden = !hidden">{{ hidden ? 'Rodyti' : 'Slėpti' }} rezultatus ({{ estimated ? 'iki ' : '' }}{{ total }})</button>
    </div>
    <p v-if="message" class="search-message" role="status">{{ message }}</p>
    <p v-else-if="busy && !cards.length" class="search-message muted" role="status">Ieškoma kortų…</p>
    <div v-if="!hidden && (cards.length || more)" class="search-result-panel">
      <p class="search-count muted" role="status">Rodoma {{ cards.length }} iš {{ estimated ? 'iki ' : '' }}{{ total }} kortų</p>
      <ul v-if="cards.length" class="search-results">
        <li v-for="card in cards" :key="card.id">
          <button class="card-hit" type="button" @click="openCard(card)">
            <img v-if="card.image" :src="card.image" alt="" width="146" loading="lazy">
            <strong>{{ card.name }}</strong>
          </button>
          <span class="search-type muted">{{ card.type }}</span>
          <q v-if="card.match_text" class="search-match" title="Atitikusio gebėjimo tekstas">{{ card.match_text }}</q>
          <slot name="actions" :card="card" />
        </li>
      </ul>
      <button v-if="more" type="button" class="button search-more" :disabled="busy" @click="run(true)">
        Rodyti daugiau ({{ estimated ? 'iki ' : '' }}{{ remaining }})
      </button>
    </div>
    <CardInfoDialog v-if="selected" :card-id="selected.id" :initial="selected.info" @close="selected = null"
      @similar="findSimilar" />
  </section>
</template>
<style scoped>
.card-search { margin-bottom: 24px; padding: clamp(12px, 2vw, 22px); border-radius: 8px; background: #e8edf2; }
.search-bar, .search-form { display: flex; align-items: stretch; gap: 10px; }
.search-form { min-width: 0; flex: 1; }
.search-input { display: flex; align-items: center; flex: 1; min-width: 0; padding: 5px 8px; gap: 8px; background: #fff; border: 1px solid #94a3b8; border-radius: 8px; }
.search-input input { min-width: 0; width: 100%; padding: 8px; border: 0; border-radius: 5px; background: #fff; color: inherit; }
.search-input input::-webkit-search-cancel-button { display: none; }
.search-clear { flex: 0 0 32px; height: 32px; padding: 0; border: 0; border-radius: 5px; background: transparent; color: #475569; font-size: 22px; line-height: 1; cursor: pointer; }
.search-clear:hover { background: #eef2f6; }
.search-submit { flex: 0 0 52px; min-height: 52px; padding: 0; }
.search-icon { position: relative; width: 19px; height: 19px; border: 2px solid currentColor; border-radius: 50%; }
.search-icon::after { content: ''; position: absolute; width: 9px; height: 2px; left: 13px; top: 16px; background: currentColor; transform: rotate(45deg); }
.search-modes { display: flex; gap: 5px; white-space: nowrap; }
.search-mode { display: inline-flex; align-items: center; gap: 4px; padding: 5px 11px; border: 1px solid #94a3b8; border-radius: 999px; background: #fff; color: #334155; font: inherit; font-size: 13px; cursor: pointer; }
.search-mode.active { border-color: #334155; background: #334155; color: #fff; }
.search-mode.ai { border-color: #781ba1; color: #781ba1; }
.search-mode.ai.active { background: #781ba1; border-color: #781ba1; color: #fff; }
.search-mode:disabled { opacity: .6; cursor: not-allowed; }
.search-match { font-size: 12px; font-style: italic; color: #475569; overflow-wrap: anywhere; }
.search-message, .search-count { margin: 14px 0 0; }
.search-results { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 12px; list-style: none; margin: 12px 0 0; padding: 0; }
.search-results li { min-width: 0; display: grid; align-content: start; gap: 4px; }
.card-hit { display: grid; gap: 6px; justify-items: start; text-align: left; background: none; padding: 0; border: 0; color: inherit; cursor: pointer; }
.card-hit:hover strong { text-decoration: underline; }
.card-hit img { display: block; width: 100%; height: auto; aspect-ratio: 488 / 680; object-fit: contain; border-radius: 7px; }
.card-hit strong, .search-type { overflow-wrap: anywhere; }
.search-type { font-size: 13px; }
.search-more { display: flex; margin: 18px auto 0; }
@media (max-width: 1150px) { .search-results { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
@media (max-width: 730px) { .search-modes { flex: 1 0 100%; flex-wrap: wrap; }
  .search-bar, .search-input { flex-wrap: wrap; }
  .search-input { gap: 4px; }
  .search-input input { flex: 1; }
  .search-toggle { margin-left: auto; }
}
@media (max-width: 480px) { .search-results { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
