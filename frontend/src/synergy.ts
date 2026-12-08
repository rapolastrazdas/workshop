import type { DeckDetail } from './decks'
import { ref, watch, type Ref } from 'vue'
import { api } from './api'

type Status = 'unknown' | 'self_sufficient' | 'isolated' | 'useless' | 'unenabled' | 'connected'
type Pair = {
  source_ability: string
  target_ability: string
  mana: boolean
  source_is_body?: boolean
  target_is_casting_cost?: boolean
}
type Related = { oracle_id: string; mana: boolean; pairs: Pair[] }
export type Counts = { enabled_by_count: number; enables_count: number }
export type CardSynergy = Counts & {
  oracle_id: string
  status: Status
  enables: Related[]
  enabled_by: Related[]
  abilities: { ability_text: string; needs_other_cards: boolean; works: boolean }[]
}

type Summary = { cards: Pick<CardSynergy, 'oracle_id' | 'status' | keyof Counts>[] }

export function useDeckSynergy(deck: Ref<DeckDetail | null>) {
  const counts = ref<Record<string, Counts>>({})
  const error = ref('')
  function record(card: Summary['cards'][number]) {
    if (card.status !== 'unknown') {
      counts.value[card.oracle_id] = { enabled_by_count: card.enabled_by_count, enables_count: card.enables_count }
    }
  }

  let summary: Promise<Summary> | undefined
  watch(deck, async (current, _, cleanup) => {
    const controller = new AbortController()
    const { signal } = controller
    cleanup(() => controller.abort())
    counts.value = {}
    error.value = ''
    summary = undefined
    if (!current?.cards?.length) return
    const path = '/decks/' + current.id + '/synergy'
    try {
      summary = api<Summary>(path, { signal })
      const result = await summary
      if (signal.aborted) return
      result.cards.forEach(record)
      // Svarstomos kortos vertinamos po vieną pagrindinės kaladės atžvilgiu.
      const main = new Set(result.cards.map(card => card.oracle_id))
      for (const card of current.cards) {
        if (card.list_name !== 'maybeboard' || main.has(card.oracle_id)) continue
        if (!main.size) {
          counts.value[card.oracle_id] = { enabled_by_count: 0, enables_count: 0 }
          continue
        }
        try {
          const detail = await api<CardSynergy>(path + '/cards/' + encodeURIComponent(card.oracle_id), { signal })
          if (signal.aborted) return
          record(detail)
        } catch {
          if (signal.aborted) return
        }
      }
    } catch {
      if (!signal.aborted) error.value = 'Kortų sąveikų analizė šiuo metu nepasiekiama.'
    }
  }, { flush: 'sync' })
  return { counts, error, summaryReady: () => summary }
}
