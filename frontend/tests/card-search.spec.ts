import { test, expect } from '@playwright/test'

test('TA-032 FR-18 L-01: shows 8 of 200 results and loads further results on demand', async ({ page }) => {
  const requests: number[] = []
  await page.route('**/api/cards/search?*', route => {
    const number = Number(new URL(route.request().url()).searchParams.get('page'))
    requests.push(number)
    const offset = number === 1 ? 0 : 8 + (number - 2) * 24
    const length = Math.min(number === 1 ? 8 : 24, 200 - offset)
    const cards = Array.from({ length }, (_, index) => {
      const id = String(offset + index + 1)
      return { id, name: 'Korta ' + id, type: 'Instant', image: null }
    })
    return route.fulfill({ json: { cards, total: 200, more: offset + length < 200 } })
  })
  await page.goto('/')
  const query = page.getByRole('searchbox')
  await query.fill('t:instant')
  await query.press('Enter')
  await expect(page.getByText('Rodoma 8 iš 200 kortų')).toBeVisible()
  await page.getByRole('button', { name: 'Rodyti daugiau (192)' }).click()
  for (const shown of [32, 56, 80, 104, 128, 152, 176, 200]) {
    await expect(page.getByText('Rodoma ' + shown + ' iš 200 kortų')).toBeVisible()
    if (shown < 200) await page.getByRole('button', { name: 'Rodyti daugiau (' + (200 - shown) + ')' }).click()
  }
  expect(requests).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9])
})

test('TA-033 FR-18 MSG-25 UI-34: shows a message when no cards are found', async ({ page }) => {
  await page.route('**/api/cards/search?*', route => route.fulfill({ json: { cards: [], total: 0, more: false } }))
  await page.goto('/')
  const query = page.getByRole('searchbox')
  await query.fill('nonexistent card')
  await query.press('Enter')
  await expect(page.getByRole('status')).toContainText('Kortų nerasta.')
  await expect(page.locator('.search-results li')).toHaveCount(0)
})

test('guest searches Scryfall and expands the results', async ({ page }) => {
  test.setTimeout(60_000)
  await page.goto('/')
  const query = page.getByRole('searchbox')
  await expect(query).toHaveAttribute('maxlength', '950')
  await expect(page.getByRole('button', { name: 'Ieškoti' })).toBeDisabled()
  await query.fill('t:instant c:u')
  await query.press('Enter')
  const hits = page.locator('.search-results li')
  await expect(hits).toHaveCount(8, { timeout: 45000 })
  await expect(page.getByText(/^Rodoma 8 iš (?:iki )?\d+ kortų$/)).toBeVisible()
  await page.getByRole('button', { name: /^Rodyti daugiau \((?:iki )?\d+\)$/ }).click()
  await expect(hits).toHaveCount(32)
  await expect(page.getByText(/^Rodoma 32 iš (?:iki )?\d+ kortų$/)).toBeVisible()
  await expect(query).toHaveValue('t:instant c:u')
  await page.getByRole('button', { name: 'Išvalyti paiešką' }).click()
  await expect(query).toHaveValue('')
  await expect(query).toBeFocused()
  await expect(hits).toHaveCount(0)
})

test('deck list can hide results and displays a syntax error instead of empty results', async ({ page }) => {
  const user = { id: 1, email: 'search@example.com' }
  await page.addInitScript(account => sessionStorage.setItem('workshop.session', JSON.stringify({
    access_token: 'test-token', expires_at: Date.now() / 1000 + 300, user: account,
  })), user)
  await page.route('**/api/auth/me', route => route.fulfill({ json: user }))
  await page.route('**/api/decks', route => route.fulfill({ json: { count: 0, decks: [] } }))
  await page.route('**/api/cards/search?*', route => (
    new URL(route.request().url()).searchParams.get('q') === 'bad'
      ? route.fulfill({ status: 400, json: { detail: 'Užklausa neteisinga. Patikrinkite sintaksę.' } })
      : route.fulfill({ json: { cards: [{ id: 'one', name: 'Card', type: 'Instant', image: null }], total: 1 } })
  ))
  await page.goto('/mano-kalades')
  const query = page.getByRole('searchbox')
  await query.fill('card')
  await page.getByRole('button', { name: 'Ieškoti' }).click()
  await expect(page.getByText('Rodoma 1 iš 1 kortų')).toBeVisible()
  await page.getByRole('button', { name: 'Slėpti rezultatus (1)' }).click()
  await expect(page.getByText('Rodoma 1 iš 1 kortų')).toHaveCount(0)
  await page.reload()
  await query.fill('card')
  await query.press('Enter')
  await page.getByRole('button', { name: 'Rodyti rezultatus (1)' }).click()
  await expect(page.getByText('Rodoma 1 iš 1 kortų')).toBeVisible()
  await query.fill('bad')
  await expect(page.getByText('Rodoma 1 iš 1 kortų')).toBeVisible()
  await expect(page.getByText('Užklausa neteisinga. Patikrinkite sintaksę.')).toHaveCount(0)
  await query.press('Enter')
  await expect(page.getByText('Užklausa neteisinga. Patikrinkite sintaksę.')).toBeVisible()
  await query.fill('card')
  await query.press('Enter')
  await expect(page.getByText('Rodoma 1 iš 1 kortų')).toBeVisible()
  await query.selectText()
  await query.press('Backspace')
  await expect(query).toHaveValue('')
  await expect(page.getByText('Rodoma 1 iš 1 kortų')).toBeVisible()
  await query.press('Enter')
  await expect(page.getByText('Rodoma 1 iš 1 kortų')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Ieškoti' })).toBeDisabled()
  await query.fill('card')
  await query.press('Enter')
  await expect(page.getByText('Rodoma 1 iš 1 kortų')).toBeVisible()
  await query.fill('')
  await page.getByRole('button', { name: 'Ieškoti' }).click()
  await expect(page.getByText('Rodoma 1 iš 1 kortų')).toHaveCount(0)
})
