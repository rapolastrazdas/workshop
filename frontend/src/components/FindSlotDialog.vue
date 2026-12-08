<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { api } from '../api'
import type { DeckCard, DeckDetail } from '../decks'

const props = defineProps<{ deckId: number; card: DeckCard }>()
const emit = defineEmits<{ close: []; saved: [deck: DeckDetail]; open: [oracleId: string] }>()
const dialog = ref<HTMLDialogElement>()
const candidates = ref<{ oracle_id: string; name: string; reason: string; image?: string | null }[]>([])
const selected = ref('')
const message = ref('Ieškoma tinkamų kortų…')
const saving = ref(false)
const controller = new AbortController()

onMounted(async () => {
  dialog.value?.showModal()
  try {
    const result = await api<{ candidates: typeof candidates.value; message: string | null }>(
      '/decks/' + props.deckId + '/recommendations/slot?card_id=' + encodeURIComponent(props.card.oracle_id),
      { signal: controller.signal })
    candidates.value = result.candidates
    message.value = result.message ?? ''
  } catch (error) {
    message.value = error instanceof Error ? error.message : 'Nepavyko gauti pasiūlymų.'
  }
})
onBeforeUnmount(() => { controller.abort(); dialog.value?.close() })

async function swap() {
  if (!selected.value || saving.value) return
  saving.value = true
  try {
    const deck = await api<DeckDetail>('/decks/' + props.deckId + '/swap', {
      method: 'POST', body: JSON.stringify({ incoming: props.card.oracle_id, outgoing: selected.value }),
    })
    emit('saved', deck)
  } catch (error) {
    message.value = error instanceof Error ? error.message : 'Nepavyko pakeisti kortų.'
  } finally { saving.value = false }
}
</script>

<template>
  <dialog ref="dialog" class="modal-dialog" aria-labelledby="slot-title" @cancel.prevent="!saving && emit('close')">
    <h2 id="slot-title">Rasti vietą</h2>
    <p>Pasirinkite, kurią pagrindinę kortą sukeisti su „{{ card.name }}“.</p>
    <p v-if="message" role="status">{{ message }}</p>
    <label v-for="candidate in candidates" :key="candidate.oracle_id" class="candidate">
      <input v-model="selected" type="radio" name="candidate" :value="candidate.oracle_id" :disabled="saving">
      <img v-if="candidate.image" class="candidate-image" :src="candidate.image" :alt="candidate.name" width="488"
        height="680" loading="lazy">
      <span><button class="card-name-link" type="button" title="Atidaryti kortos informaciją"
        @click.prevent.stop="emit('open', candidate.oracle_id)">{{ candidate.name }}</button><br>{{ candidate.reason }}</span>
    </label>
    <div class="dialog-actions">
      <button class="button" :disabled="saving" @click="emit('close')">Atšaukti</button>
      <button class="button button-primary" :disabled="!selected || saving" @click="swap">Pakeisti</button>
    </div>
  </dialog>
</template>

<style scoped>
/* Didelis paveikslėlis, kad kortos tekstą būtų galima perskaityti; siauruose ekranuose tekstas nukeliamas žemiau. */
.candidate { display: flex; flex-wrap: wrap; align-items: center; gap: .6rem 1rem; padding: .8rem 0; border-bottom: 1px solid #e2e8f0; cursor: pointer; }
.candidate span { flex: 1 1 180px; min-width: 0; line-height: 1.4; }
.candidate-image { display: block; flex-shrink: 0; width: min(240px, 100%); height: auto; aspect-ratio: 488 / 680; object-fit: contain; border-radius: 10px; }
</style>
