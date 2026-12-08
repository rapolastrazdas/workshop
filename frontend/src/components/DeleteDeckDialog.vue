<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, ApiError, auth } from '../api'
import type { DeckSummary } from '../decks'
import { showNotice } from '../notices'
import { router } from '../router'

const props = defineProps<{ deck: DeckSummary }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
const cancelButton = ref<HTMLButtonElement>()
const message = ref('')
const busy = ref(false)
let previousFocus: HTMLElement | null = null

onMounted(() => {
  previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
  dialog.value?.showModal()
  cancelButton.value?.focus()
})
onBeforeUnmount(() => { dialog.value?.close(); previousFocus?.focus() })
watch(() => auth.session, (session) => { if (!session) emit('close') })

function cancel(event?: Event) {
  event?.preventDefault()
  event?.stopPropagation()
  if (!busy.value) emit('close')
}

async function remove() {
  if (busy.value) return
  busy.value = true
  message.value = ''
  try {
    await api(`/decks/${props.deck.id}`, { method: 'DELETE' })
    showNotice(`Kaladė „${props.deck.name}“ ištrinta.`, '/mano-kalades')
    await router.replace({ name: 'decks' })
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 401)) {
      message.value = error instanceof Error ? error.message : 'Nepavyko ištrinti kaladės. Bandykite dar kartą.'
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <dialog ref="dialog" class="modal-dialog" aria-labelledby="delete-deck-title" aria-describedby="delete-deck-description" @cancel="cancel">
    <div class="dialog-header">
      <h2 id="delete-deck-title">Ištrinti kaladę?</h2>
      <button class="dialog-close" type="button" aria-label="Uždaryti" :disabled="busy" @click="cancel()">×</button>
    </div>
    <p id="delete-deck-description">Kaladė „<strong>{{ deck.name }}</strong>“ ir visos jos kortos bus ištrintos. Šio veiksmo atšaukti negalima.</p>
    <p v-if="message" class="error-banner" role="alert">{{ message }}</p>
    <div class="dialog-actions">
      <button ref="cancelButton" class="button" type="button" :disabled="busy" @click="cancel()">Atšaukti</button>
      <button class="button button-destructive" type="button" :disabled="busy" @click="remove">{{ busy ? 'Trinama…' : 'Ištrinti' }}</button>
    </div>
  </dialog>
</template>
