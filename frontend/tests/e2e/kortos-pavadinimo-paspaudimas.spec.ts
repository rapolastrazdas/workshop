// Redaktoriuje paspaudus kortos pavadinimą rekomendacijose, išgryninimo ar vietos paieškos lange atidaromas
// kortos informacijos langas; jį uždarius ankstesni rezultatai lieka nepakitę.
import { expect, test } from '@playwright/test'
import { candidate, deckPath, existingCard, recommendationDeck } from '../fixtures/recommendation-deck'

test.beforeEach(async ({ page }) => {
  await recommendationDeck(page)
  await page.route('**/api/cards/*', route => route.fulfill({ json: {
    id: route.request().url().split('/').pop(), name: 'Kortos informacija', faces: [], type_line: 'Creature',
    mana_cost: '', oracle_text: '', image: null,
  } }))
  await page.route('**' + deckPath + '/synergy/cards/*', route => route.fulfill({ status: 404, json: {} }))
})

test('TA-234 NI-16.2 NI-11.1: rekomendacijose pavadinimas atidaro kortą, o rekomendacijos lieka', async ({ page }) => {
  let calls = 0
  await page.route('**' + deckPath + '/recommendations/additions', route => {
    calls++
    return route.fulfill({ json: { analyzable: true,
      recommendations: [{ card: candidate, enables: [], enabled_by: [] }] } })
  })
  await page.goto('/kalades/16')
  await page.getByRole('button', { name: 'Siūlyti kortas' }).click()
  const panel = page.getByRole('complementary', { name: 'Siūlomos kortos' })
  await panel.getByRole('button', { name: candidate.name! }).click()
  const info = page.getByRole('dialog', { name: 'Kortos informacija' })
  await expect(info).toBeVisible()
  await info.getByRole('button', { name: 'Uždaryti langą' }).click()
  await expect(info).toBeHidden()
  await expect(panel.getByRole('heading', { name: candidate.name! })).toBeVisible()
  expect(calls).toBe(1)
})

test('TA-234 NI-11.1: išgryninimo lange pavadinimas atidaro kortą, o pasirinkimai lieka', async ({ page }) => {
  await page.route('**' + deckPath + '/communities', route => route.fulfill({ json: { analyzable: true,
    communities: [{ number: 1, size: 1, cards: [], top_cards: [],
      removals: [{ oracle_id: existingCard.oracle_id, reason: 'Nepriklauso potinkliui.' }] }] } }))
  await page.goto('/kalades/16')
  await page.getByRole('button', { name: 'Išgryninti kaladę' }).click()
  const purify = page.getByRole('dialog', { name: 'Išgryninti kaladę' })
  await purify.getByRole('radio').check()
  const box = purify.getByRole('checkbox')
  await purify.getByRole('button', { name: existingCard.name! }).click()
  await expect(box).not.toBeChecked()
  const info = page.getByRole('dialog', { name: 'Kortos informacija' })
  await expect(info).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(info).toBeHidden()
  await expect(purify).toBeVisible()
  await expect(purify.getByRole('radio')).toBeChecked()
  await box.check()
  await expect(box).toBeChecked()
})

test('TA-234 NI-11.1: vietos paieškos lange pavadinimas atidaro kortą, o langas lieka', async ({ page }) => {
  const incoming = { ...candidate, quantity: 1, list_name: 'maybeboard' }
  await page.route('**' + deckPath, route => route.fulfill({ json: {
    id: 16, name: 'Kaladė', card_count: 3, colors: [], colors_known: true, cards: [existingCard, incoming] } }))
  await page.route('**' + deckPath + '/recommendations/slot?card_id=candidate', route => route.fulfill({ json: {
    candidates: [{ oracle_id: existingCard.oracle_id, name: existingCard.name, reason: 'Atsieta.' }] } }))
  await page.goto('/kalades/16')
  await page.getByRole('button', { name: 'Rasti vietą' }).click()
  const slot = page.getByRole('dialog', { name: 'Rasti vietą' })
  await slot.getByRole('button', { name: existingCard.name! }).click()
  const info = page.getByRole('dialog', { name: 'Kortos informacija' })
  await expect(info).toBeVisible()
  await info.getByRole('button', { name: 'Uždaryti langą' }).click()
  await expect(slot).toBeVisible()
  await expect(slot.getByRole('radio')).not.toBeChecked()
})

test('TA-234 NI-16.2: ryšių sąraše kortos pavadinimas atidaro kortą, o rekomendacijos lieka', async ({ page }) => {
  await page.route('**' + deckPath + '/recommendations/additions', route => route.fulfill({ json: {
    analyzable: true, recommendations: [{ card: candidate,
      enables: [existingCard.name + ' (mana)'], enabled_by: [] }] } }))
  await page.goto('/kalades/16')
  await page.getByRole('button', { name: 'Siūlyti kortas' }).click()
  const panel = page.getByRole('complementary', { name: 'Siūlomos kortos' })
  await panel.getByRole('button', { name: 'Rodyti ryšius' }).click()
  await expect(panel.getByText('Įgalina: Academy Manufactor (mana)')).toBeVisible()
  await panel.getByRole('button', { name: existingCard.name!, exact: true }).click()
  const info = page.getByRole('dialog', { name: 'Kortos informacija' })
  await expect(info).toBeVisible()
  await expect(info.getByRole('group', { name: 'Pagrindinių kortų kiekis' })).toContainText('3')
  await info.getByRole('button', { name: 'Uždaryti langą' }).click()
  await expect(panel.getByRole('button', { name: existingCard.name!, exact: true })).toBeVisible()
})
