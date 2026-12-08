import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'
import { candidate, deckPath, recommendationDeck } from '../fixtures/recommendation-deck'

const additions = '**' + deckPath + '/recommendations/additions'
const result = { analyzable: true, recommendations: [{
  card: candidate, enables: ['Academy Manufactor'], enabled_by: ['Thraben Inspector'],
}] }

test('TA-116 TA-122 TA-118 FR-23 FR-24 MSG-29 L-13: tuščios kaladės skydeliai naudoja serverio rekomendacijas', async ({ page, request }) => {
  const password = randomUUID()
  const registration = await request.post('/api/auth/register', { data: {
    email: `ni16-${randomUUID()}@example.com`, password, password_confirmation: password,
  } })
  expect(registration.status()).toBe(201)
  const session = await registration.json()
  const headers = { Authorization: `Bearer ${session.access_token}` }
  try {
    const creation = await request.post('/api/decks', { headers, data: { name: 'NI-16 patikra' } })
    expect(creation.status()).toBe(201)
    const { deck } = await creation.json()
    const path = `/api/decks/${deck.id}`
    const before = await (await request.get(path, { headers })).json()
    await page.addInitScript(value => sessionStorage.setItem('workshop.session', value), JSON.stringify(session))
    await page.goto(`/kalades/${deck.id}`)

    for (const [kind, button, heading] of [
      ['additions', 'Siūlyti kortas', 'Siūlomos kortos'],
      ['removals', 'Siūlyti šalinimus', 'Siūlomi šalinimai'],
    ]) {
      const response = page.waitForResponse(resp => new URL(resp.url()).pathname === `${path}/recommendations/${kind}`)
      const trigger = page.getByRole('button', { name: button })
      await expect(trigger).toBeEnabled()
      await trigger.click()
      expect((await response).ok()).toBe(true)
      const panel = page.getByRole('complementary', { name: heading })
      await expect(panel.getByRole('status')).toHaveText('Kaladės analizei reikia bent vienos pagrindinės kortos.')
      await expect(panel.getByRole('button', { name: /^(Pridėti|Išimti)$/ })).toHaveCount(0)
      await panel.getByRole('button', { name: 'Uždaryti rekomendacijas' }).click()
      await expect(panel).toHaveCount(0)
    }

    expect(await (await request.get(path, { headers })).json()).toEqual(before)
  } finally {
    expect((await request.delete('/api/auth/account', { headers, data: { password } })).status()).toBe(204)
  }
})

test('TA-117 FR-27 NFR-75: rekomendacija pritaikoma tik paspaudus „Pridėti“', async ({ page }) => {
  const { events, read } = await recommendationDeck(page)
  await page.route(additions, route => {
    events.push('additions')
    return route.fulfill({ json: events.includes('add') ? { ...result, recommendations: [] } : result })
  })
  await page.goto('/kalades/16')
  const before = await read()
  await page.getByRole('button', { name: 'Siūlyti kortas' }).click()
  const panel = page.getByRole('complementary', { name: 'Siūlomos kortos' })
  // Ryšių sąrašai paslėpti, kol nepaspaudžiamas „Rodyti ryšius“.
  await expect(panel.getByText(/Įgalina:/)).toHaveCount(0)
  await panel.getByRole('button', { name: 'Rodyti ryšius' }).click()
  await expect(panel.getByText('Įgalina: Academy Manufactor')).toBeVisible()
  await expect(panel.getByText('Įgalinama: Thraben Inspector')).toBeVisible()
  await expect(panel.getByRole('button', { name: /atmesti/i })).toHaveCount(0)
  expect(await read()).toEqual(before)
  expect(events).toEqual(['synergy', 'additions'])

  await panel.getByRole('button', { name: 'Pridėti' }).click()
  await expect(panel.getByText('Šiuo metu tinkamų kortų pasiūlyti nepavyko.')).toBeVisible()
  expect(events).toEqual(['synergy', 'additions', 'add', 'synergy', 'additions'])
  const saved = await read()
  expect(saved.card_count).toBe(4)
  expect(saved.cards).toContainEqual({ ...candidate, list_name: 'main', quantity: 1 })
})

test('TA-118 UI-15 UI-18 L-13: skydelis dešinėje neuždengia kaladės ir uždaromas', async ({ page }) => {
  await recommendationDeck(page)
  await page.route(additions, route => route.fulfill({ json: result }))
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/kalades/16')
  const trigger = page.getByRole('button', { name: 'Siūlyti kortas' })
  await expect(trigger).toContainText('✦')
  await expect(trigger).toHaveCSS('color', 'rgb(120, 27, 161)')
  await trigger.click()
  const panel = page.getByRole('complementary', { name: 'Siūlomos kortos' })
  const composition = page.locator('.deck-composition')
  await expect(composition.getByText('Academy Manufactor', { exact: true })).toBeVisible()
  await expect(panel).toHaveAccessibleDescription(
    'Kortos, kurios įgalina daugiausia jūsų kaladės kortų. Rodomos tik kaladės spalvų kortos.',
  )
  await expect(panel.getByRole('heading', { name: 'Bygone Bishop' })).toBeVisible()
  const deckBox = (await composition.boundingBox())!
  const panelBox = (await panel.boundingBox())!
  const mainBox = (await composition.locator('.editor-main').boundingBox())!
  const maybeboardBox = (await composition.locator('.maybeboard-panel').boundingBox())!
  expect(maybeboardBox.x).toBeGreaterThanOrEqual(mainBox.x + mainBox.width)
  expect(maybeboardBox.y).toBeLessThan(mainBox.y + mainBox.height)
  expect(panelBox.x).toBeGreaterThanOrEqual(deckBox.x + deckBox.width)
  expect(panelBox.y).toBeLessThan(deckBox.y)
  await page.setViewportSize({ width: 390, height: 844 })
  const narrowMain = (await composition.locator('.editor-main').boundingBox())!
  const narrowMaybeboard = (await composition.locator('.maybeboard-panel').boundingBox())!
  expect(narrowMaybeboard.y).toBeGreaterThanOrEqual(narrowMain.y + narrowMain.height)
  await panel.getByRole('button', { name: 'Uždaryti rekomendacijas' }).click()
  await expect(panel).toHaveCount(0)
  await expect(trigger).toHaveAttribute('aria-expanded', 'false')
})

test('TA-117 FR-27 NFR-75: nepavykus išsaugoti kaladė atkuriama, pasiūlymas lieka', async ({ page }) => {
  const { events, read } = await recommendationDeck(page)
  await page.route(additions, route => {
    events.push('additions')
    return route.fulfill({ json: result })
  })
  await page.route('**' + deckPath + '/cards', route => route.fulfill({ status: 500, json: {} }))
  await page.goto('/kalades/16')
  const before = await read()
  await page.getByRole('button', { name: 'Siūlyti kortas' }).click()
  const panel = page.getByRole('complementary', { name: 'Siūlomos kortos' })
  await panel.getByRole('button', { name: 'Pridėti' }).click()
  await expect(page.getByText('Pakeitimo išsaugoti nepavyko, jis atšauktas. Bandykite dar kartą.')).toBeVisible()
  await expect(panel.getByRole('button', { name: 'Pridėti' })).toBeEnabled()
  await expect(page.locator('.editor-main').getByText('Bygone Bishop', { exact: true })).toHaveCount(0)
  expect(events).toEqual(['synergy', 'additions'])
  expect(await read()).toEqual(before)
})
