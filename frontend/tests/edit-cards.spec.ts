import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

test('TA-018 FR-04 MSG-07: expired session during card addition redirects to login', async ({ page }) => {
  const user = { id: 1, email: 'expired-editor@example.com' }
  const deck = { id: 9, name: 'Kaladė', card_count: 0, colors: [], colors_known: true, cards: [] }
  await page.addInitScript(account => sessionStorage.setItem('workshop.session', JSON.stringify({
    access_token: 'test-token', expires_at: Date.now() / 1000 + 300, user: account,
  })), user)
  await page.route('**/api/auth/me', route => route.fulfill({ json: user }))
  await page.route('**/api/decks/9', route => route.fulfill({ json: deck }))
  await page.route('**/api/cards/search?*', route => route.fulfill({ json: {
    cards: [{ id: 'sol-ring', name: 'Sol Ring', type: 'Artifact', image: null }],
    total: 1, more: false,
  } }))
  await page.route('**/api/decks/9/cards', route => {
    expect(route.request().method()).toBe('POST')
    expect(route.request().postDataJSON()).toEqual({ oracle_id: 'sol-ring', list_name: 'main', action: 'add' })
    return route.fulfill({ status: 401, json: { detail: 'Sesija baigėsi. Prisijunkite iš naujo.' } })
  })

  await page.goto('/kalades/9')
  const query = page.getByRole('searchbox')
  await query.fill('Sol Ring')
  await query.press('Enter')
  const rejected = page.waitForResponse(response => response.url().endsWith('/api/decks/9/cards') && response.status() === 401)
  await page.getByRole('button', { name: '+ Pagrindinis', exact: true }).click()
  await rejected
  await expect(page).toHaveURL(/\/prisijungimas$/)
  await expect(page.getByText('Sesija baigėsi. Prisijunkite iš naujo.', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => sessionStorage.getItem('workshop.session'))).toBeNull()
})

test('TA-091 FR-16 MSG-21 NI-09.6: restores the previous count on save failure', async ({ page }) => {
  const user = { id: 1, email: 'ni09@example.com' }
  const deck = {
    id: 9, name: 'Kaladė', card_count: 1, colors: [], colors_known: true,
    cards: [{
      oracle_id: 'sol-ring', list_name: 'main', quantity: 1, name: 'Sol Ring',
      mana_cost: '{1}', mana_value: 1, is_land: false,
    }],
  }
  const response = Promise.withResolvers<void>()
  await page.addInitScript(account => sessionStorage.setItem('workshop.session', JSON.stringify({
    access_token: 'test-token', expires_at: Date.now() / 1000 + 300, user: account,
  })), user)
  await page.route('**/api/auth/me', route => route.fulfill({ json: user }))
  await page.route('**/api/decks/9', route => route.fulfill({ json: deck }))
  await page.route('**/api/decks/9/synergy', route => route.fulfill({ json: { cards: [] } }))
  await page.route('**/api/decks/9/cards/sol-ring', async route => {
    expect(route.request().method()).toBe('PATCH')
    expect(route.request().postDataJSON()).toEqual({ list_name: 'main', action: 'decrease' })
    await response.promise
    await route.fulfill({ status: 500 })
  })

  await page.goto('/kalades/9')
  const card = page.getByRole('button', { name: 'Sol Ring', exact: true })
  try {
    await page.getByRole('button', { name: 'Sumažinti kiekį' }).click()
    await expect(page.getByText('Kortų: 0', { exact: true })).toBeVisible()
    await expect(card).toHaveCount(0)
  } finally {
    response.resolve()
  }
  await expect(page.getByRole('alert')).toContainText('Pakeitimo išsaugoti nepavyko, jis atšauktas. Bandykite dar kartą.')
  await expect(page.getByText('Kortų: 1', { exact: true })).toBeVisible()
  await expect(card).toBeVisible()
})

test('TA-086 TA-088 TA-089 TA-090 TA-095 TA-226 FR-16 NI-09.1 NI-09.2 NI-09.3 NI-09.4 NI-10.1 NI-10.2 NI-10.3 NI-10.4: saves deck edits automatically and restores them after reload', async ({ page, request }) => {
  const password = randomUUID()
  const registration = await request.post('/api/auth/register', { data: {
    email: `ni09-${randomUUID()}@example.com`, password, password_confirmation: password,
  } })
  expect(registration.status()).toBe(201)
  const session = await registration.json()
  const headers = { Authorization: `Bearer ${session.access_token}` }
  try {
    const created = await request.post('/api/decks', { headers, data: { name: 'NI-09 patikra' } })
    expect(created.status()).toBe(201)
    const { deck } = await created.json()
    await page.addInitScript(value => sessionStorage.setItem('workshop.session', value), JSON.stringify(session))
    await page.goto(`/kalades/${deck.id}`)
    await page.getByRole('button', { name: 'Sintaksė', exact: true }).click()
    await page.getByRole('searchbox').fill('Sol Ring')
    await page.getByRole('button', { name: 'Ieškoti' }).click()
    const hit = page.locator('.search-results li').filter({ has: page.getByText('Sol Ring', { exact: true }) })
    await hit.getByRole('button', { name: '+ Pagrindinis' }).click()
    const rows = page.locator('.deck-card-list li')
    const main = rows.first()
    await expect(main).toContainText('1×')
    await main.getByLabel('Padidinti kiekį').click()
    await expect(page.getByRole('button', { name: 'Išsaugoti', exact: true })).toHaveCount(0)
    await expect(main).toContainText('2×')
    await hit.getByRole('button', { name: '+ Svarstomos' }).click()
    await expect(rows).toHaveCount(2)
    await expect(main.getByLabel('Padidinti kiekį')).toBeEnabled()
    await page.reload()
    await expect(main).toContainText('2×')
    await main.getByRole('button', { name: 'Perkelti į svarstomas' }).click()
    await expect(rows).toHaveCount(1)
    await expect(main).toContainText('3×')
    await expect(page.getByText('Kortų: 0', { exact: true })).toBeVisible()
    await main.getByRole('button', { name: 'Perkelti į pagrindines' }).click()
    await expect(page.getByText('Kortų: 3', { exact: true })).toBeVisible()
    await expect(main.getByLabel('Padidinti kiekį')).toBeEnabled()
    await page.reload()
    await expect(main).toContainText('3×')
    await main.getByLabel('Sumažinti kiekį').click()
    await expect(main).toContainText('2×')
    await main.getByLabel('Sumažinti kiekį').click()
    await expect(main).toContainText('1×')
    await page.getByRole('searchbox').fill('Sol Ring')
    await page.getByRole('searchbox').press('Enter')
    await hit.getByRole('button', { name: '+ Svarstomos' }).click()
    await expect(rows).toHaveCount(2)
    await main.getByLabel('Sumažinti kiekį').click()
    await expect(rows).toHaveCount(1)
    await rows.last().getByRole('button', { name: 'Pašalinti' }).click()
    await expect(rows).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Nustatymai' })).toBeEnabled()
  } finally {
    expect((await request.delete('/api/auth/account', { headers, data: { password } })).status()).toBe(204)
  }
})
