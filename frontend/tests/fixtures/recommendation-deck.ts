import { expect, type Page } from '@playwright/test'
import { previewDeckEdit, type DeckCard, type DeckCardPreview, type DeckDetail } from '../../src/decks'

const user = { id: 1, email: 'ni16@example.com' }
export const deckPath = '/api/decks/16'
export const existingCard: DeckCard = {
  oracle_id: 'existing', name: 'Academy Manufactor', mana_cost: '{3}', mana_value: 3,
  is_land: false, quantity: 3, list_name: 'main',
}
export const candidate: DeckCardPreview = {
  oracle_id: 'candidate', name: 'Bygone Bishop', mana_cost: '{2}{W}', mana_value: 3, is_land: false,
}

export async function recommendationDeck(page: Page) {
  let deck: DeckDetail = {
    id: 16, name: 'Rekomendacijų kaladė', card_count: 3, colors: [], colors_known: true, cards: [existingCard],
  }
  const events: string[] = []
  await page.addInitScript(sessionUser => {
    sessionStorage.setItem('workshop.session', JSON.stringify({
      access_token: 'test-session', expires_at: Date.now() / 1000 + 3600, user: sessionUser,
    }))
  }, user)
  await page.route('**/api/auth/me', route => route.fulfill({ json: user }))
  await page.route('**' + deckPath, route => route.fulfill({ json: deck }))
  await page.route('**' + deckPath + '/synergy', route => {
    events.push('synergy')
    return route.fulfill({ json: { analyzable: true, cards: [] } })
  })
  await page.route('**' + deckPath + '/cards', route => {
    expect(route.request().method()).toBe('POST')
    expect(route.request().postDataJSON()).toEqual({ oracle_id: candidate.oracle_id, list_name: 'main', action: 'add' })
    events.push('add')
    deck = previewDeckEdit(deck, candidate, 'main', 'add')
    return route.fulfill({ json: deck })
  })
  await page.route('**' + deckPath + '/cards/' + existingCard.oracle_id, route => {
    expect(route.request().method()).toBe('PATCH')
    expect(route.request().postDataJSON()).toEqual({ list_name: 'main', action: 'decrease' })
    events.push('decrease')
    deck = previewDeckEdit(deck, existingCard, 'main', 'decrease')
    return route.fulfill({ json: deck })
  })
  await page.route('https://svgs.scryfall.io/card-symbols/*.svg', route => route.fulfill({
    contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg"/>',
  }))
  return { events, read: () => page.evaluate(async path => (await fetch(path)).json(), deckPath) }
}
