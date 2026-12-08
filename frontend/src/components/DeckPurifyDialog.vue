<script setup lang="ts">
// L-16 „Išgryninti kaladę“ (NI-20, FR-28, AL-05–AL-08).
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, ApiError, auth } from '../api'
import type { DeckDetail } from '../decks'
import { cardCountLabel, type Communities, type PurificationAction } from '../purification'

const props = defineProps<{ deck: DeckDetail; saving: boolean }>()
const emit = defineEmits<{ close: []; apply: [action: PurificationAction, oracleIds: string[]]; open: [oracleId: string] }>()
const dialog = ref<HTMLDialogElement>()
const result = ref<Communities | null>(null)
const pending = ref(true)
const error = ref('')
const selected = ref<number | null>(null)
const checked = ref<string[]>([])
let previousFocus: HTMLElement | null = null
let controller: AbortController | undefined

const names = computed(() => {
  const map = new Map<string, string>()
  for (const card of props.deck.cards ?? []) map.set(card.oracle_id, card.name ?? card.oracle_id)
  return map
})
const lands = computed(() => new Set((props.deck.cards ?? []).filter(card => card.is_land).map(card => card.oracle_id)))
const community = computed(() => result.value?.communities.find(item => item.number === selected.value) ?? null)
// Žemės niekada nesiūlomos; kortos, kurios jau nebėra pagrindinėse, praleidžiamos.
const suggestions = computed(() => {
  const main = new Set((props.deck.cards ?? []).filter(card => card.list_name === 'main').map(card => card.oracle_id))
  return (community.value?.removals ?? []).filter(item => main.has(item.oracle_id) && !lands.value.has(item.oracle_id))
})
const allChecked = computed(() => suggestions.value.length > 0 && checked.value.length === suggestions.value.length)

function cardName(id: string) {
  return names.value.get(id) ?? 'Nežinoma korta'
}

async function load() {
  controller?.abort()
  controller = new AbortController()
  const { signal } = controller
  pending.value = true
  error.value = ''
  result.value = null
  selected.value = null
  checked.value = []
  try {
    const response = await api<Communities>('/decks/' + props.deck.id + '/communities', { signal })
    if (signal.aborted) return
    result.value = response
  } catch (cause) {
    if (signal.aborted || (cause instanceof ApiError && cause.status === 401)) return
    error.value = 'Nepavyko rasti sinergijų potinklių. Bandykite dar kartą.'
  } finally {
    if (!signal.aborted) pending.value = false
  }
}

watch(selected, () => { checked.value = [] })
watch(() => auth.session, session => { if (!session) emit('close') })

function toggleAll() {
  checked.value = allChecked.value ? [] : suggestions.value.map(item => item.oracle_id)
}

function apply(action: PurificationAction) {
  const ids = suggestions.value.map(item => item.oracle_id).filter(id => checked.value.includes(id))
  if (!ids.length || props.saving) return
  emit('apply', action, ids)
}

function cancel(event?: Event) {
  event?.preventDefault()
  event?.stopPropagation()
  emit('close')
}

onMounted(() => {
  previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
  dialog.value?.showModal()
  void load()
})
onBeforeUnmount(() => { controller?.abort(); dialog.value?.close(); previousFocus?.focus() })
</script>

<template>
  <dialog ref="dialog" class="modal-dialog purify-dialog" aria-labelledby="purify-title"
    aria-describedby="purify-description" @cancel="cancel">
    <div class="dialog-header">
      <h2 id="purify-title"><span class="ai-icon" aria-hidden="true">✦</span> Išgryninti kaladę</h2>
      <button class="dialog-close" type="button" aria-label="Uždaryti" @click="cancel()">×</button>
    </div>
    <p id="purify-description">Pasirinkite sinergijų potinklį, kurį norite palikti. Jam nepriklausančias kortas
      galėsite išimti arba perkelti į svarstomas. Žemės kortos nesiūlomos.</p>
    <p v-if="pending" class="muted" role="status">Ieškoma sinergijų potinklių…</p>
    <div v-else-if="error" class="purify-error">
      <p class="error-banner" role="alert">{{ error }}</p>
      <button class="button" type="button" @click="load">Bandyti dar kartą</button>
    </div>
    <template v-else-if="result">
      <p v-if="result.message" class="purify-message muted" role="status">{{ result.message }}</p>
      <fieldset v-if="result.communities.length" class="communities">
        <legend>Sinergijų potinkliai</legend>
        <label v-for="item in result.communities" :key="item.number" class="community"
          :class="{ selected: selected === item.number }">
          <input v-model="selected" type="radio" name="community" :value="item.number" />
          <span>
            <strong>Potinklis {{ item.number }}</strong> · {{ cardCountLabel(item.size) }}
            <span class="community-cards">{{ item.top_cards.map(cardName).join(', ') }}</span>
          </span>
        </label>
      </fieldset>
      <section v-if="community" class="purify-suggestions" aria-labelledby="purify-suggestions-title">
        <div class="suggestions-heading">
          <h3 id="purify-suggestions-title">Potinkliui {{ community.number }} nepriklausančios kortos</h3>
          <button v-if="suggestions.length" class="button" type="button" @click="toggleAll">
            {{ allChecked ? 'Nežymėti nė vienos' : 'Žymėti visas' }}</button>
        </div>
        <p v-if="!suggestions.length" class="muted" role="status">Visos kaladės kortos priklauso šiam potinkliui.</p>
        <ul v-else class="suggestion-list">
          <li v-for="item in suggestions" :key="item.oracle_id">
            <label>
              <input v-model="checked" type="checkbox" :value="item.oracle_id" />
              <img v-if="item.image" class="suggestion-image" :src="item.image" alt="" width="56" loading="lazy">
              <span><button class="card-name-link" type="button" title="Atidaryti kortos informaciją"
                @click.prevent.stop="emit('open', item.oracle_id)">{{ cardName(item.oracle_id) }}</button>
                <span class="reason">{{ item.reason }}</span></span>
            </label>
          </li>
        </ul>
      </section>
    </template>
    <div class="dialog-actions">
      <button class="button" type="button" @click="cancel()">Atšaukti</button>
      <template v-if="community && suggestions.length">
        <button class="button" type="button" :disabled="saving || !checked.length" @click="apply('move')">
          Perkelti į svarstomas</button>
        <button class="button button-destructive" type="button" :disabled="saving || !checked.length"
          @click="apply('remove')">Išimti</button>
      </template>
    </div>
  </dialog>
</template>

<style scoped>
.purify-dialog { width: 720px; }
.ai-icon { color: #781ba1; }
.purify-message, .purify-error { margin: 0 0 16px; }
.communities { display: grid; gap: 8px; margin: 0 0 20px; padding: 0; border: 0; }
.communities legend { margin-bottom: 8px; font-weight: 650; }
.community { display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; border: 1px solid #dce1e6;
  border-radius: 8px; background: #f5f6f8; cursor: pointer; }
.community.selected { border-color: #781ba1; background: #f5eafa; }
.community input, .suggestion-list input { margin-top: 4px; }
.community-cards { display: block; color: #475569; font-size: 14px; }
.suggestions-heading { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 8px; }
.suggestions-heading h3 { margin: 0; font-size: 17px; }
.suggestion-list { display: grid; gap: 6px; max-height: 320px; overflow-y: auto; list-style: none; margin: 0 0 20px; padding: 0; }
.suggestion-list label { display: flex; gap: 10px; align-items: flex-start; padding: 6px 4px; cursor: pointer; }
.suggestion-list label { align-items: center; }
.suggestion-image { display: block; flex-shrink: 0; width: 56px; height: auto; aspect-ratio: 488 / 680; object-fit: contain; border-radius: 4px; }
.reason { display: block; color: #475569; font-size: 14px; }
</style>
