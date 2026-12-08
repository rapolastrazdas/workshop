<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import type { CardInfo } from '../cards'
import ManaCost from './ManaCost.vue'

const props = defineProps<{ cardId: string; initial?: CardInfo; editor?: boolean }>()
const emit = defineEmits<{ close: []; similar: [name: string] }>()
const dialog = ref<HTMLDialogElement>()
const info = ref(props.initial)
const loading = ref(false)
const error = ref('')
const controller = new AbortController()
const faces = computed(() => {
  const card = info.value
  if (!card) return []
  return card.faces.length
    ? card.faces.map((face, index) => ({
        ...face,
        image: face.image ?? (index === 0 ? card.image : null),
        artist: face.artist ?? card.artist,
      }))
    : [card]
})
const images = computed(() => faces.value.filter((face, index, list) =>
  face.image && list.findIndex(other => other.image === face.image) === index,
))

async function load() {
  loading.value = true
  error.value = ''
  try {
    info.value = await api<CardInfo>(`/cards/${encodeURIComponent(props.cardId)}`, { signal: controller.signal }, false)
  } catch (cause) {
    if (!controller.signal.aborted && !info.value) error.value = cause instanceof Error ? cause.message : 'Įvyko klaida. Bandykite dar kartą.'
  } finally {
    loading.value = false
  }
}

// „Rasti panašias“ (NI-15.1): langas uždaromas, o paieška įjungia režimą „Panašios kortos“.
function findSimilar() {
  if (!info.value) return
  const name = info.value.name
  emit('close')
  emit('similar', name)
}

onMounted(() => {
  dialog.value?.showModal()
  if (!images.value.length) void load()
})

onBeforeUnmount(() => {
  controller.abort()
  dialog.value?.close()
})
</script>

<template>
  <dialog ref="dialog" class="modal-dialog card-info-dialog" aria-labelledby="card-info-title"
    @cancel.prevent="emit('close')">
    <div class="dialog-header">
      <h2 id="card-info-title">Kortos informacija</h2>
      <button class="dialog-close" type="button" aria-label="Uždaryti langą" @click="emit('close')">×</button>
    </div>
    <div class="card-info-layout" :class="{ 'has-card': info }">
      <div v-if="info" class="card-info-images">
        <img v-for="face in images" :key="face.image ?? undefined" :src="face.image ?? undefined" :alt="face.name" width="280">
        <p v-if="!images.length" class="muted">Paveikslėlio nėra.</p>
      </div>
      <div class="card-info-content">
        <p v-if="loading && !info" role="status">Kraunama kortos informacija…</p>
        <div v-else-if="error" class="card-info-error">
          <p class="error-banner" role="alert">{{ error }}</p>
          <button class="button" type="button" @click="load">Bandyti dar kartą</button>
        </div>
        <template v-else-if="info">
          <h3 v-if="faces.length > 1" class="card-info-full-name">{{ info.name }}</h3>
          <section v-for="(face, index) in faces" :key="index" class="card-info-face">
            <h3>{{ face.name }} <ManaCost v-if="face.mana_cost" class="card-info-mana" :cost="face.mana_cost" /></h3>
            <p v-if="face.type">{{ face.type }}</p>
            <p v-if="face.text" class="card-info-text">{{ face.text }}</p>
            <p v-if="face.power != null && face.toughness != null">{{ face.power }}/{{ face.toughness }}</p>
            <p v-if="face.artist" class="muted card-info-artist">Iliustracija: {{ face.artist }}</p>
          </section>
          <slot />
        </template>
        <button class="button similar-button" type="button" :disabled="!info" @click="findSimilar">
          <span aria-hidden="true">✦</span> Rasti panašias
        </button>
      </div>
    </div>
    <div v-if="editor" class="card-info-analysis">
      <slot name="analysis" />
      <section>
        <h3>Ištraukimo tikimybė</h3>
        <p class="muted">Ištraukimo tikimybė dar neskaičiuojama.</p>
      </section>
    </div>
  </dialog>
</template>

<style scoped>
.card-info-dialog { width: 960px; }
.card-info-layout { margin-bottom: 18px; }
.card-info-layout.has-card { display: grid; grid-template-columns: minmax(0, 32%) minmax(0, 1fr); gap: 24px; align-items: start; }
.card-info-images { display: grid; gap: 12px; }
.card-info-images img { display: block; width: 100%; height: auto; border-radius: 10px; }
.card-info-full-name { margin: 0 0 10px; }
.card-info-face { margin: 0 0 16px; border: 1px solid #cbd5e1; border-top: 3px solid #334155; border-radius: 0 0 6px 6px; background: #fff; }
.card-info-face > * { margin: 0; padding: 10px 14px; }
.card-info-face > * + * { border-top: 1px solid #e2e8f0; }
.card-info-face h3 { font-size: 19px; line-height: 1.35; overflow-wrap: anywhere; }
.card-info-mana { margin-left: 6px; color: #475569; font-size: 14px; }
.card-info-text { white-space: pre-line; overflow-wrap: anywhere; }
.card-info-artist { font-size: 14px; }
.card-info-error { margin-bottom: 16px; }
.similar-button { border-color: #9a72b0; color: #68338b; background: #fff; }
.card-info-analysis { border-top: 1px solid #e2e8f0; display: flex; flex-wrap: wrap; gap: 12px 32px; }
@media (max-width: 620px) {
  .card-info-layout.has-card { grid-template-columns: minmax(0, 1fr); gap: 16px; }
  .card-info-images img { max-width: 220px; }
}
</style>
