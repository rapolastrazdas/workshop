import type { DeckCardPreview } from './decks'

export type RecommendationKind = 'additions' | 'removals'

// NI-17 ir NI-18 atsakymai pateikia jau surikiuotus pasiūlymus su kortų duomenimis.
// Pridėjimo pagrindimo sąrašuose pateikiami kaladės kortų pavadinimai.
export type Recommendation = { card: DeckCardPreview } & (
  | { enables: string[]; enabled_by: string[] }
  | { reason: string }
)

export type Recommendations = {
  // false žymi kaladę be pagrindinių kortų, o tuščias sąrašas – tinkamų pasiūlymų nebuvimą.
  analyzable: boolean
  recommendations: Recommendation[]
}
