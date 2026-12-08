import { expect, test } from '@playwright/test'
import { candidate, deckPath, existingCard, recommendationDeck } from '../fixtures/recommendation-deck'

test('TA-128 TA-125 FR-25 L-15: atšaukimas nekeičia kaladės, patvirtinimas sukeičia kopijas', async ({ page }) => {
  await recommendationDeck(page)
  const incoming = { ...candidate, quantity: 1, list_name: 'maybeboard' }
  const deck = { id: 16, name: 'Kaladė', card_count: 3, colors: [], colors_known: true, cards: [existingCard, incoming] }
  let swaps = 0
  await page.route('**' + deckPath, route => route.fulfill({ json: deck }))
  await page.route('**' + deckPath + '/recommendations/slot?card_id=candidate', route => route.fulfill({
    json: { candidates: [{ ...existingCard, reason: 'Neturi ryšių su kitomis kaladės kortomis.' }] },
  }))
  await page.route('**' + deckPath + '/synergy', route => route.fulfill({
    json: { cards: [{ oracle_id: existingCard.oracle_id, status: 'connected', enabled_by_count: swaps, enables_count: 0 }] },
  }))
  await page.route('**' + deckPath + '/synergy/cards/*', route => route.fulfill({ status: 404, json: {} }))
  await page.route('**' + deckPath + '/swap', route => {
    expect(route.request().postDataJSON()).toEqual({ incoming: candidate.oracle_id, outgoing: existingCard.oracle_id })
    swaps++
    return route.fulfill({ json: { ...deck, cards: [
      { ...existingCard, quantity: 2 }, { ...incoming, list_name: 'main' },
      { ...existingCard, quantity: 1, list_name: 'maybeboard' },
    ] } })
  })
  await page.goto('/kalades/16')
  const trigger = page.getByRole('button', { name: 'Rasti vietą' })
  const existingRow = page.locator('.editor-main li').filter({ hasText: existingCard.name! })
  await expect(existingRow).toContainText('↙ Įgalinama: 0')
  await trigger.click()
  const dialog = page.getByRole('dialog', { name: 'Rasti vietą' })
  await expect(dialog.getByRole('button', { name: 'Pakeisti' })).toBeDisabled()
  await dialog.getByRole('radio').check()
  await dialog.getByRole('button', { name: 'Atšaukti' }).click()
  expect(swaps).toBe(0)
  await trigger.click()
  await dialog.getByRole('radio').check()
  await dialog.getByRole('button', { name: 'Pakeisti' }).click()
  await expect(dialog).toHaveCount(0)
  await expect(page.locator('.maybeboard-panel')).toContainText('Academy Manufactor')
  await expect(page.locator('.editor-main')).toContainText('Bygone Bishop')
  await expect(existingRow).toContainText('↙ Įgalinama: 1')
  expect(swaps).toBe(1)
})
