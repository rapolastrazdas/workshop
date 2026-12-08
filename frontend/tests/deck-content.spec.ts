import { expect, test } from '@playwright/test'
import type { DeckCard } from '../src/decks'

const user = { id: 1, email: 'ni08@example.com' }
const summary = { id: 8, name: 'Bandomoji kaladė', card_count: 0, colors: [], colors_known: true }
const plains: DeckCard = {
  oracle_id: 'plains', list_name: 'main', quantity: 4, name: 'Plains',
  mana_cost: '', mana_value: 0, is_land: true,
}
const expensive: DeckCard = {
  oracle_id: 'expensive', list_name: 'main', quantity: 2, name: 'Expensive Spell',
  mana_cost: '{5}{R}', mana_value: 6, is_land: false,
}
const zero: DeckCard = {
  oracle_id: 'zero', list_name: 'main', quantity: 1, name: 'Zero Spell',
  mana_cost: '{0}', mana_value: 0, is_land: false,
}
const candidate: DeckCard = {
  ...expensive, list_name: 'maybeboard', quantity: 3,
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript(sessionUser => {
    sessionStorage.setItem('workshop.session', JSON.stringify({
      access_token: 'test-session', expires_at: Date.now() / 1000 + 3600, user: sessionUser,
    }))
  }, user)
  await page.route('**/api/auth/me', route => route.fulfill({ json: user }))
})

test('TA-083 TA-085 TA-094 FR-12 UI-01 MSG-19 NI-08.1 NI-08.2 NI-08.3 NI-08.4 NI-08.5: shows the empty invitation and groups cards after import', async ({ page }) => {
  let imported = false
  await page.route('https://svgs.scryfall.io/card-symbols/*.svg', route => route.fulfill({
    contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg"/>',
  }))
  const otherValues = [1, 2, 3, 4, 5, 7].map(mana_value => ({
    ...zero, oracle_id: 'card-' + mana_value, name: 'Card ' + mana_value, mana_value,
  }))
  const updated = { ...summary, card_count: 13, colors: ['W', 'R'] }
  await page.route('**/api/decks/8/synergy', route => route.fulfill({ json: { cards: [] } }))
  await page.route('**/api/decks/8', route => {
    if (route.request().method() === 'PATCH') {
      imported = true
      return route.fulfill({ json: { deck: updated, import_result: {
        imported: 10, unrecognized_lines: [], moved_to_maybeboard: 0, main_card_limit: 500,
      } } })
    }
    return route.fulfill({ json: imported
      ? { ...updated, cards: [plains, expensive, zero, candidate, ...otherValues] }
      : { ...summary, cards: [] } })
  })
  await page.goto('/kalades/8')
  await expect(page.getByText('Kaladėje dar nėra kortų. Ieškokite kortų arba importuokite kortų sąrašą.')).toBeVisible()
  await page.getByRole('button', { name: 'Nustatymai' }).click()
  const settings = page.getByRole('dialog')
  await settings.locator('textarea').fill('4 Plains')
  await settings.getByRole('button', { name: 'Išsaugoti', exact: true }).click()

  await expect(page.getByText('Kortų: 13', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: summary.name, level: 1 })).toBeVisible()
  const colors = page.getByRole('list', { name: 'Kaladės spalvos' })
  await expect(colors.getByRole('img', { name: 'Balta', exact: true })).toBeVisible()
  await expect(colors.getByRole('img', { name: 'Raudona', exact: true })).toBeVisible()
  await expect(colors.getByRole('img', { name: 'Raudona', exact: true }).locator('img')).toHaveAttribute(
    'src', 'https://svgs.scryfall.io/card-symbols/R.svg',
  )
  for (const manaValue of [0, 1, 2, 3, 4, 5]) {
    await expect(page.getByRole('heading', { name: manaValue + ' (1)', exact: true })).toBeVisible()
  }
  await expect(page.getByRole('heading', { name: '6+ (3)', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Žemės (4)', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Svarstomos kortos (3)', exact: true })).toBeVisible()
  const rows = page.getByRole('listitem').filter({ hasText: 'Expensive Spell' })
  await expect(rows).toHaveCount(2)
  await expect(rows.first()).toContainText('2×')
  await expect(rows.first().getByRole('img', { name: 'Manos kaina: {5}{R}' })).toBeVisible()
  await expect(rows.last()).toContainText('3×')

  const main = page.locator('.editor-main')
  const maybeboard = page.locator('.maybeboard-panel')
  await page.setViewportSize({ width: 1600, height: 900 })
  expect((await maybeboard.boundingBox())!.x).toBeGreaterThan((await main.boundingBox())!.x)
  await page.setViewportSize({ width: 360, height: 800 })
  const mainBox = (await main.boundingBox())!
  expect((await maybeboard.boundingBox())!.y).toBeGreaterThan(mainBox.y + mainBox.height)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
})
