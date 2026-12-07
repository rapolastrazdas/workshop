<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { api, ApiError } from '../api'
import { dismissNotice, notice, showNotice } from '../notices'

const props = defineProps<{ deckId: number }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
const text = ref<string | null>(null)
const loading = ref(false)
const copying = ref(false)
const error = ref('')
const copyError = ref('')
const controller = new AbortController()

async function load() {
  loading.value = true
  error.value = ''
  try {
    const result = await api<{ text: string }>(`/decks/${props.deckId}/export`, { signal: controller.signal })
    text.value = result.text
  } catch (cause) {
    if (!controller.signal.aborted && !(cause instanceof ApiError && cause.status === 401)) {
      error.value = cause instanceof ApiError ? cause.message : 'Nepavyko eksportuoti kaladės. Bandykite dar kartą.'
    }
  } finally {
    loading.value = false
  }
}

async function copy() {
  if (text.value === null || copying.value) return
  copying.value = true
  copyError.value = ''
  try {
    await navigator.clipboard.writeText(text.value)
    if (dialog.value?.open) showNotice('Sąrašas nukopijuotas.', undefined, 'info', dialog.value)
  } catch {
    if (dialog.value?.open) copyError.value = 'Nepavyko nukopijuoti sąrašo. Pažymėkite tekstą ir nukopijuokite jį rankiniu būdu.'
  } finally {
    copying.value = false
  }
}

onMounted(() => {
  dialog.value?.showModal()
  void load()
})
onBeforeUnmount(() => {
  controller.abort()
  if (notice.target === dialog.value) dismissNotice()
  dialog.value?.close()
})
</script>

<template>
  <dialog ref="dialog" class="modal-dialog" aria-labelledby="export-title" @cancel.prevent="emit('close')">
    <div class="dialog-header">
      <h2 id="export-title">Eksportas</h2>
      <button type="button" class="dialog-close" aria-label="Uždaryti" @click="emit('close')">×</button>
    </div>
    <p v-if="loading" role="status">Ruošiamas kortų sąrašas…</p>
    <template v-else-if="error">
      <p class="error-banner" role="alert">{{ error }}</p>
      <button type="button" class="button" @click="load">Bandyti dar kartą</button>
    </template>
    <template v-else-if="text !== null">
      <div class="field">
        <p id="export-help" class="field-help">Nukopijuokite sąrašą ir įklijuokite jį į kitą įrankį.</p>
        <textarea :value="text" aria-label="Kortų sąrašas" aria-describedby="export-help" readonly></textarea>
      </div>
      <p v-if="copyError" class="error-banner" role="alert">{{ copyError }}</p>
      <div class="dialog-actions">
        <button type="button" class="button button-primary" :disabled="copying" @click="copy">Kopijuoti</button>
      </div>
    </template>
  </dialog>
</template>

<style scoped>
.field textarea {
  height: clamp(210px, 55dvh, 390px);
  margin-top: 12px;
  background: #f5f7fa;
  border-color: #d7dfe8;
}
.dialog-actions .button { min-width: 120px; }
</style>
