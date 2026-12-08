// Playwright: TS-07 Panašių kortų paieška.
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju.
// Naršyklės testai imituoja API atsakymus (serverio dalį tikrina test_search_similar.py).
import { expect, test, type Page } from '@playwright/test'
import { candidate, existingCard, recommendationDeck } from '../fixtures/recommendation-deck'

const info = (id: string, name: string) => ({
  id, name, type: 'Instant', mana_cost: '{R}', text: '', image: null, artist: null, power: null, toughness: null, faces: [],
})
const bolt = { id: 'bolt', name: 'Lightning Bolt', type: 'Instant', image: null, mana_value: 1, info: info('bolt', 'Lightning Bolt') }
const similar = (id: string, name: string) => ({
  id, name, type: 'Instant', image: null, mana_value: 1, info: info(id, name),
  similarity: 0.9, match_text: name + ' deals 3 damage to any target.',
})

async function mockSearch(page: Page, hits = [similar('chain', 'Chain Lightning')]) {
  const requests: { mode: string | null; q: string | null }[] = []
  await page.route('**/api/cards/search?*', route => {
    const params = new URL(route.request().url()).searchParams
    requests.push({ mode: params.get('mode'), q: params.get('q') })
    const cards = params.get('mode') === 'similar' ? hits : [bolt]
    return route.fulfill({ json: { cards, total: cards.length, more: false } })
  })
  return requests
}

// TA-049 · TS-07 · E
// Įvestis: L-11 spaudžiama „Rasti panašias“ (taip pat svečiui)
// Laukiama: Langas uždaromas, įjungiamas režimas „Panašios kortos“, pavadinimas įrašomas į lauką,
//   rodomi rezultatai
test('TA-049 FR-20 FR-21: svečias spaudžia „Rasti panašias“ kortos informacijos lange', async ({ page }) => {
  const requests = await mockSearch(page)
  await page.route('**/api/cards/bolt', route => route.fulfill({ json: bolt.info }))
  await page.goto('/')
  const search = page.getByRole('searchbox')
  await search.fill('lightning bolt')
  await search.press('Enter')
  await page.getByRole('button', { name: 'Lightning Bolt', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Kortos informacija' })
  await dialog.getByRole('button', { name: 'Rasti panašias' }).click()
  await expect(dialog).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Panašios kortos' })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('searchbox', { name: 'Kortų paieška (Panašios kortos)' })).toHaveValue('Lightning Bolt')
  await expect(page.getByRole('button', { name: 'Chain Lightning', exact: true })).toBeVisible()
  await expect(page.getByText('Chain Lightning deals 3 damage to any target.')).toBeVisible()
  expect(requests).toEqual([{ mode: 'natural', q: 'lightning bolt' }, { mode: 'similar', q: 'Lightning Bolt' }])
})

test('TA-049 FR-20 FR-21: redaktoriuje „Rasti panašias“ ieško panašių į kaladės kortą', async ({ page }) => {
  await recommendationDeck(page)
  const requests = await mockSearch(page)
  await page.route('**/api/cards/' + existingCard.oracle_id, route => route.fulfill({ json: info('existing', existingCard.name!) }))
  await page.route('**/api/decks/16/synergy/cards/*', route => route.fulfill({ json: { analyzable: false } }))
  await page.goto('/kalades/16')
  await page.locator('.editor-main').getByRole('button', { name: existingCard.name!, exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Kortos informacija' })
  await dialog.getByRole('button', { name: 'Rasti panašias' }).click()
  await expect(dialog).toHaveCount(0)
  await expect(page.getByRole('searchbox')).toHaveValue(existingCard.name!)
  await expect(page.getByRole('button', { name: 'Chain Lightning', exact: true })).toBeVisible()
  expect(requests).toEqual([{ mode: 'similar', q: existingCard.name }])
})

// TA-050 · TS-07 · E
// Įvestis: Redaktoriuje panašių kortų rezultatai
// Laukiama: Prie kiekvieno – „+ Pagrindinis“ ir „+ Svarstomos“
test('TA-050 FR-20 UI-20: redaktoriuje panašias kortas galima pridėti į abu sąrašus', async ({ page }) => {
  const { events } = await recommendationDeck(page)
  const requests = await mockSearch(page, [similar(candidate.oracle_id, candidate.name!)])
  await page.goto('/kalades/16')
  await page.getByRole('button', { name: 'Panašios kortos' }).click()
  const search = page.getByRole('searchbox', { name: 'Kortų paieška (Panašios kortos)' })
  await expect(search).toHaveAttribute('maxlength', '150')
  await search.fill('Academy Manufactor')
  await search.press('Enter')
  const hit = page.locator('.search-results li').filter({ hasText: candidate.name! })
  await expect(hit.getByRole('button', { name: '+ Svarstomos' })).toBeVisible()
  await hit.getByRole('button', { name: '+ Pagrindinis' }).click()
  await expect.poll(() => events.includes('add')).toBe(true)
  expect(requests).toEqual([{ mode: 'similar', q: 'Academy Manufactor' }])
})
