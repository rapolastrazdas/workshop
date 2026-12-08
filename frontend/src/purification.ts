// NI-20: kaladės išgryninimas pagal sinergijų potinklius (FR-28, AL-05–AL-07).

export type PurificationAction = 'remove' | 'move'

export type CommunitySuggestion = { oracle_id: string; reason: string; image?: string | null }

export type Community = {
  number: number
  size: number
  cards: string[]
  top_cards: string[]
  // Pasirinkus šį potinklį siūlomos išimti kortos jau surikiuotos serveryje, todėl sąsaja
  // potinklį pasirinkus į serverį nebesikreipia (AL-06).
  removals: CommunitySuggestion[]
}

export type Communities = {
  // false žymi kaladę be pagrindinių kortų (MSG-29).
  analyzable: boolean
  message?: string | null
  k?: number | null
  communities: Community[]
}

const plural = new Intl.PluralRules('lt')
export function cardCountLabel(count: number): string {
  const form = plural.select(count)
  return `${count} ${form === 'one' ? 'korta' : form === 'few' ? 'kortos' : 'kortų'}`
}
