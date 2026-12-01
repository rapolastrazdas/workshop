import { test, expect } from '@playwright/test'

test('TA-075 NI-05.5 NI-05.7: result follows the mockup and corrected lines require an explicit button click', async ({ page }) => {
  const deck = { id: 501, name: 'Hues & Clues', card_count: 2, colors: ['R'], colors_known: true }
  let writes = 0
  await page.route('**/api/decks', (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    writes++
    return route.fulfill({ status: 201, json: { deck, import_result: {
      imported: 2, moved_to_maybeboard: 0, main_card_limit: 500,
      unrecognized_lines: [{ text: '1 Sol Rign (C21) 263', list_name: 'main' }],
    } } })
  })
  await page.route('**/api/decks/501', (route) => {
    if (route.request().method() === 'PATCH') {
      writes++
      expect(route.request().postDataJSON()).toEqual({ card_list: '1 Sol Ring (C21) 263' })
      return route.fulfill({ json: { deck: { ...deck, card_count: 3 }, import_result: {
        imported: 1, unrecognized_lines: [], moved_to_maybeboard: 0, main_card_limit: 500,
      } } })
    }
    const cards = [
      { oracle_id: 'bolt', list_name: 'main', quantity: 2, name: 'Lightning Bolt', mana_cost: '{R}', mana_value: 1, is_land: false },
    ]
    if (writes === 2) {
      cards.push({ oracle_id: 'ring', list_name: 'main', quantity: 1, name: 'Sol Ring', mana_cost: '{1}', mana_value: 1, is_land: false })
    }
    return route.fulfill({ json: { ...deck, card_count: writes === 2 ? 3 : 2, cards } })
  })
  await page.goto('/registracija')
  await page.getByLabel('El. paštas', { exact: true }).fill(`ni05-${Date.now()}@example.com`)
  await page.getByLabel('Slaptažodis', { exact: true }).fill('Password123!')
  await page.getByLabel('Pakartokite slaptažodį').fill('Password123!')
  await page.getByRole('button', { name: 'Registruotis', exact: true }).click()
  await expect(page).toHaveURL(/\/mano-kalades$/)
  await page.getByRole('button', { name: '+ Nauja kaladė', exact: true }).click()
  const creation = page.getByRole('dialog', { name: 'Nauja kaladė', exact: true })
  await creation.getByLabel('Pavadinimas (nebūtinas)', { exact: true }).fill(deck.name)
  await creation.getByLabel('Kortų sąrašas (nebūtinas)', { exact: true }).fill('2 Lightning Bolt\n1 Sol Rign (C21) 263')
  expect(writes).toBe(0)
  await creation.getByRole('button', { name: 'Sukurti', exact: true }).click()
  const result = page.getByRole('dialog', { name: 'Importo rezultatas', exact: true })
  await expect(result).toBeVisible()
  await expect(result.getByText('Atpažintos kortos jau įrašytos į kaladę „Hues & Clues“.', { exact: true })).toBeVisible()
  await expect(result.getByText('Viena korta eilutėje: kiekis ir pavadinimas.', { exact: true })).toBeVisible()
  await expect(result.getByRole('button', { name: 'Uždaryti', exact: true })).toBeVisible()
  await expect(result.getByRole('button', { name: 'Uždaryti langą', exact: true })).toBeVisible()
  const corrected = result.getByLabel('Neatpažintos eilutės', { exact: true })
  await expect(corrected).toHaveValue('1 Sol Rign (C21) 263')
  await corrected.fill('1 Sol Ring (C21) 263')
  expect(writes).toBe(1)
  await result.getByRole('button', { name: 'Importuoti pataisytas', exact: true }).click()
  await expect(result).toHaveCount(0)
  expect(writes).toBe(2)
  await expect(page.getByText('Kortų: 3', { exact: true })).toBeVisible()
  await expect(page.getByText('Sol Ring', { exact: true })).toBeVisible()
})

test('TA-223 NI-05.8: reports how many cards were moved to maybeboard', async ({ page }) => {
  const user = { id: 1, email: 'overflow@example.com' }
  const deck = { id: 502, name: 'Importo riba', card_count: 500, colors: [], colors_known: true }
  await page.addInitScript(account => sessionStorage.setItem('workshop.session', JSON.stringify({
    access_token: 'test-token', expires_at: Date.now() / 1000 + 300, user: account,
  })), user)
  await page.route('**/api/auth/me', route => route.fulfill({ json: user }))
  await page.route('**/api/decks', route => route.request().method() === 'POST'
    ? route.fulfill({ status: 201, json: { deck, import_result: {
        imported: 502, moved_to_maybeboard: 2, main_card_limit: 500, unrecognized_lines: [],
      } } })
    : route.fulfill({ json: { count: 0, decks: [] } }))
  await page.route('**/api/decks/502', route => route.fulfill({ json: { ...deck, cards: [] } }))
  await page.goto('/mano-kalades')
  await page.getByRole('button', { name: '+ Nauja kaladė', exact: true }).click()
  await page.getByLabel('Kortų sąrašas (nebūtinas)', { exact: true }).fill('498 Plains\n4 Sol Ring')
  await page.getByRole('button', { name: 'Sukurti', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Importo rezultatas' })
  await expect(dialog.getByRole('status')).toHaveText('Viršyta 500 pagrindinių kortų riba. Į svarstomas perkelta kortų: 2.')
})
