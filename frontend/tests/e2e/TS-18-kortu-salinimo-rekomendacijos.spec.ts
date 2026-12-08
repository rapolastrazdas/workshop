import { expect, test } from '@playwright/test'
import { deckPath, existingCard, recommendationDeck } from '../fixtures/recommendation-deck'

test('TA-123 FR-27 L-14: „Išimti“ pašalina tik vieną kortos kopiją', async ({ page }) => {
  const { events, read } = await recommendationDeck(page)
  const reason = 'Neturi ryšių su kitomis kaladės kortomis.'
  await page.route('**' + deckPath + '/recommendations/removals', route => {
    events.push('removals')
    return route.fulfill({ json: {
      analyzable: true, recommendations: [{ card: existingCard, reason, enables: ['Bygone Bishop'], enabled_by: ['Plains'] }],
    } })
  })
  await page.goto('/kalades/16')
  await page.getByRole('button', { name: 'Siūlyti šalinimus' }).click()
  const panel = page.getByRole('complementary', { name: 'Siūlomi šalinimai' })
  await expect(panel).toHaveAccessibleDescription('Pirmiausia rodomos atsietos kortos. Žemės kortos nesiūlomos.')
  await expect(panel.getByText(reason)).toBeVisible()
  // Ryšių sąrašai paslėpti, kol nepaspaudžiamas „Rodyti ryšius“.
  await expect(panel.getByText(/Įgalina:/)).toHaveCount(0)
  await panel.getByRole('button', { name: 'Rodyti ryšius' }).click()
  await expect(panel.getByText('Įgalina: Bygone Bishop')).toBeVisible()
  await expect(panel.getByText('Įgalinama: Plains')).toBeVisible()
  expect((await read()).cards[0].quantity).toBe(3)

  await panel.getByRole('button', { name: 'Išimti' }).click()
  await expect.poll(() => events.slice()).toEqual(['synergy', 'removals', 'decrease', 'synergy', 'removals'])
  await expect(panel.getByText(reason)).toBeVisible()
  await expect(page.locator('.editor-main').getByRole('listitem').filter({ hasText: existingCard.name! }))
    .toContainText('2×')
  expect((await read()).cards[0].quantity).toBe(2)
})
