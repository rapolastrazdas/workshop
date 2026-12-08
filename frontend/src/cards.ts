export type CardFace = {
  name: string
  type: string
  mana_cost: string
  text: string
  image: string | null
  artist: string | null
  power: string | null
  toughness: string | null
}

export type CardInfo = CardFace & { id: string; faces: CardFace[] }

export type SearchHit = {
  id: string
  name: string
  type: string
  image: string | null
  info: CardInfo
  mana_value: number | null
  // Režimu „Natūrali kalba“ – artimiausios užklausai būsenos gebėjimo originalus tekstas (NI-14.4).
  match_text?: string
}

export type SearchMode = 'syntax' | 'natural' | 'similar'

// UI-06, PJ-01, PJ-02, PJ-05: režimų pavadinimai, užuominos ir didžiausias užklausos ilgis.
export const searchModes: Record<SearchMode, { label: string; placeholder: string; maxLength: number; ai: boolean; available: boolean }> = {
  syntax: {
    label: 'Sintaksė', placeholder: 'Įveskite kortos pavadinimą arba „Scryfall“ užklausą', maxLength: 950, ai: false, available: true,
  },
  natural: {
    label: 'Natūrali kalba', placeholder: 'Aprašykite efektą angliškai, pvz., draw a card when a creature dies', maxLength: 200, ai: true, available: true,
  },
  similar: {
    label: 'Panašios kortos', placeholder: 'Įveskite kortos pavadinimą angliškai', maxLength: 150, ai: true, available: false,
  },
}

export const defaultSearchMode: SearchMode = 'natural'

export function isSearchMode(value: unknown): value is SearchMode {
  return typeof value === 'string' && Object.hasOwn(searchModes, value)
}

// Pakeitus režimą įvestas tekstas sutrumpinamas iki to režimo ribos.
export function fitQuery(query: string, mode: SearchMode): string {
  return query.slice(0, searchModes[mode].maxLength)
}
