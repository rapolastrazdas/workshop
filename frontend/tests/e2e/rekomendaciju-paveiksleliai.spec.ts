// Pasiūlymų kortų paveikslėliai: pridėjimo (NI-17), šalinimo (NI-18) ir keitimo (NI-19) pasiūlymuose
// rodomas kortos paveikslėlis, kaip ir paieškos rezultatuose (UI-02).
import { expect, test } from '@playwright/test'
import { candidate, deckPath, existingCard, recommendationDeck } from '../fixtures/recommendation-deck'

const image = (name: string) => `https://cards.scryfall.io/normal/front/${name}.jpg`

test.beforeEach(async ({ page }) => {
  await page.route('https://cards.scryfall.io/**', route => route.fulfill({
    contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg" width="488" height="680"/>',
  }))
})

test('TA-234 UI-02: siūlomų pridėti ir išimti kortų paveikslėliai', async ({ page }) => {
  await recommendationDeck(page)
  await page.route('**' + deckPath + '/recommendations/additions', route => route.fulfill({ json: {
    analyzable: true, recommendations: [{ card: candidate, image: image('bishop'), enables: [], enabled_by: [] }],
  } }))
  await page.route('**' + deckPath + '/recommendations/removals', route => route.fulfill({ json: {
    analyzable: true, recommendations: [{ card: existingCard, image: image('manufactor'),
      reason: 'Neturi ryšių su kitomis kaladės kortomis.', enables: [], enabled_by: [] }],
  } }))
  await page.goto('/kalades/16')
  await page.getByRole('button', { name: 'Siūlyti kortas' }).click()
  const additions = page.getByRole('complementary', { name: 'Siūlomos kortos' })
  await expect(additions.getByRole('img', { name: candidate.name! })).toHaveAttribute('src', image('bishop'))
  await page.getByRole('button', { name: 'Siūlyti šalinimus' }).click()
  const removals = page.getByRole('complementary', { name: 'Siūlomi šalinimai' })
  await expect(removals.getByRole('img', { name: existingCard.name! })).toHaveAttribute('src', image('manufactor'))
})

test('TA-234 UI-02: kortų, kurias siūloma pakeisti, paveikslėliai', async ({ page }) => {
  await recommendationDeck(page)
  const incoming = { ...candidate, quantity: 1, list_name: 'maybeboard' }
  await page.route('**' + deckPath, route => route.fulfill({ json: {
    id: 16, name: 'Kaladė', card_count: 3, colors: [], colors_known: true, cards: [existingCard, incoming] } }))
  await page.route('**' + deckPath + '/recommendations/slot?card_id=candidate', route => route.fulfill({ json: {
    candidates: [{ oracle_id: existingCard.oracle_id, name: existingCard.name, image: image('manufactor'),
      reason: 'Neturi ryšių su kitomis kaladės kortomis.' }],
  } }))
  await page.route('**' + deckPath + '/synergy/cards/*', route => route.fulfill({ status: 404, json: {} }))
  await page.goto('/kalades/16')
  await page.getByRole('button', { name: 'Rasti vietą' }).click()
  const dialog = page.getByRole('dialog', { name: 'Rasti vietą' })
  await expect(dialog.getByRole('img', { name: existingCard.name! })).toHaveAttribute('src', image('manufactor'))
})
