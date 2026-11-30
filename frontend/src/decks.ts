export type ManaColor = 'W' | 'U' | 'B' | 'R' | 'G'

export type DeckSummary = {
  id: number
  name: string
  card_count: number
  colors: ManaColor[]
  colors_known: boolean
}

export type DeckList = { count: number; decks: DeckSummary[] }

export type DeckCard = {
  oracle_id: string
  list_name: 'main' | 'maybeboard'
  quantity: number
  name: string | null
  mana_cost: string | null
  mana_value: number | null
  is_land: boolean
}

export type DeckDetail = DeckSummary & { cards: DeckCard[] }
export type DeckCardAction = 'add' | 'decrease' | 'remove' | 'move'
export type DeckCardPreview = Omit<DeckCard, 'list_name' | 'quantity'>

export function previewDeckEdit(
  deck: DeckDetail, card: DeckCardPreview, list: DeckCard['list_name'], action: DeckCardAction,
): DeckDetail {
  const cards = [...(deck.cards ?? [])]
  const index = cards.findIndex(row => row.oracle_id === card.oracle_id && row.list_name === list)
  const source = cards[index]

  if (action === 'add') {
    if (source) cards[index] = { ...source, quantity: source.quantity + 1 }
    else cards.push({ ...card, list_name: list, quantity: 1 })
  } else if (source) {
    if (action === 'decrease' && source.quantity > 1) {
      cards[index] = { ...source, quantity: source.quantity - 1 }
    } else {
      cards.splice(index, 1)
      if (action === 'move') {
        const destination = list === 'main' ? 'maybeboard' : 'main'
        const target = cards.findIndex(row => row.oracle_id === card.oracle_id && row.list_name === destination)
        if (target === -1) cards.push({ ...source, list_name: destination })
        else cards[target] = { ...cards[target], quantity: cards[target].quantity + source.quantity }
      }
    }
  }
  return {
    ...deck,
    cards,
    card_count: cards.reduce((sum, row) => sum + (row.list_name === 'main' ? row.quantity : 0), 0),
  }
}

export type ImportResult = {
  imported: number
  unrecognized_lines: { text: string; list_name: 'main' | 'maybeboard' }[]
  skipped_main: number
}

export type DeckWrite = { deck: DeckSummary; import_result: ImportResult | null }

let pendingImport: { deckId: number; result: ImportResult } | null = null

export function rememberImport(deckId: number, result: ImportResult | null) {
  pendingImport = result ? { deckId, result } : null
}

export function consumeImport(deckId: number): ImportResult | null {
  const result = pendingImport?.deckId === deckId ? pendingImport.result : null
  pendingImport = null
  return result
}

const plural = new Intl.PluralRules('lt')
export function deckCountLabel(count: number): string {
  const form = plural.select(count)
  return `${count} ${form === 'one' ? 'kaladė' : form === 'few' ? 'kaladės' : 'kaladžių'}`
}
