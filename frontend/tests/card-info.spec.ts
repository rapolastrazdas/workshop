import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

test('TA-053 TA-055 TA-056 TA-057 TA-028 NI-11.1 NI-11.5 NI-11.6 NI-13.2: guest opens a search result and closes it using Escape or the close button', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Sintaksė', exact: true }).click()
  const search = page.getByRole('searchbox')
  await search.fill('lightning bol')
  await search.press('Enter')
  const result = page.getByRole('button', { name: 'Lightning Bolt', exact: true })
  await expect(result.locator('img')).toHaveAttribute('src', /^https:\/\/cards\.scryfall\.io\//, { timeout: 15000 })
  await expect(result.locator('img')).not.toHaveCSS('object-fit', 'cover')
  await result.click({ timeout: 15000 })
  const dialog = page.getByRole('dialog', { name: 'Kortos informacija' })
  const image = dialog.getByRole('img', { name: 'Lightning Bolt' })
  await expect(image).toHaveAttribute('src', /^https:\/\/cards\.scryfall\.io\//)
  await expect(image).not.toHaveCSS('object-fit', 'cover')
  await expect(dialog.getByText('Lightning Bolt deals 3 damage to any target.')).toBeVisible()
  await expect(dialog.getByRole('img', { name: 'Manos kaina: {R}' })).toBeVisible()
  await expect(dialog.getByText('Instant', { exact: true })).toBeVisible()
  await expect(dialog.getByRole('button', { name: 'Rasti panašias' })).toBeDisabled()
  await expect(dialog.getByRole('button', { name: '+ Pagrindinis', exact: true })).toHaveCount(0)
  await expect(dialog.getByRole('button', { name: '+ Svarstomos', exact: true })).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await result.click()
  await dialog.getByRole('button', { name: 'Uždaryti langą' }).click()
  await expect(dialog).toHaveCount(0)
})

test('TA-054 TA-057 NI-11.1 NI-11.4: editor opens a deck card and saves additions to both lists', async ({ page, request }) => {
  const password = randomUUID()
  const response = await request.post('/api/auth/register', { data: {
    email: `ni11-${randomUUID()}@example.com`, password, password_confirmation: password,
  } })
  expect(response.status()).toBe(201)
  const session = await response.json()
  const headers = { Authorization: `Bearer ${session.access_token}` }
  try {
    const created = await request.post('/api/decks', {
      headers, data: { name: 'NI-11 patikra', card_list: '1 Lightning Bolt' },
    })
    expect(created.status()).toBe(201)
    const { deck } = await created.json()
    await page.addInitScript(value => sessionStorage.setItem('workshop.session', value), JSON.stringify(session))
    await page.goto(`/kalades/${deck.id}`)
    await page.getByRole('button', { name: 'Lightning Bolt', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: 'Kortos informacija' })
    await expect(dialog.getByText('Lightning Bolt deals 3 damage to any target.')).toBeVisible()
    await dialog.getByRole('button', { name: '+ Pagrindinis', exact: true }).click()
    await expect(dialog.locator('[aria-label="Kiekis pagrindinių kortų sąraše"]')).toHaveText('2')
    await dialog.getByRole('button', { name: '+ Svarstomos', exact: true }).click()
    await expect(dialog.locator('[aria-label="Kiekis svarstomų kortų sąraše"]')).toHaveText('1')
    await dialog.getByRole('button', { name: '+ Svarstomos', exact: true }).click()
    await expect(dialog.locator('[aria-label="Kiekis svarstomų kortų sąraše"]')).toHaveText('2')
    await dialog.getByRole('button', { name: 'Sumažinti svarstomų kortų kiekį' }).click()
    await expect(dialog.locator('[aria-label="Kiekis svarstomų kortų sąraše"]')).toHaveText('1')
    await dialog.getByRole('button', { name: 'Sumažinti pagrindinių kortų kiekį' }).click()
    await expect(dialog.locator('[aria-label="Kiekis pagrindinių kortų sąraše"]')).toHaveText('1')
    await expect(dialog.getByRole('button', { name: '+ Pagrindinis', exact: true })).toBeEnabled()
    await page.reload()
    await expect(page.getByText('Kortų: 1', { exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Svarstomos kortos (1)' })).toBeVisible()
  } finally {
    expect((await request.delete('/api/auth/account', { headers, data: { password } })).status()).toBe(204)
  }
})

test('TA-052 NI-11.2: shows the details and images of both card faces', async ({ page }) => {
  const first = {
    name: 'Delver of Secrets', type: 'Creature — Human Wizard', mana_cost: '{U}',
    text: 'At the beginning of your upkeep, look at the top card of your library.',
    power: '1', toughness: '1', artist: 'Nils Hamm', image: 'https://cards.scryfall.io/display/front/test.webp',
  }
  const second = {
    name: 'Insectile Aberration', type: 'Creature — Human Insect', mana_cost: '',
    text: 'Flying', power: '3', toughness: '2', artist: 'Nils Hamm',
    image: 'https://cards.scryfall.io/display/back/test.webp',
  }
  const card = { ...first, id: 'delver', name: first.name + ' // ' + second.name, faces: [first, second] }
  await page.route('https://cards.scryfall.io/**', route => route.fulfill({ contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg"/>' }))
  const hit = { ...card, image: 'https://cards.scryfall.io/grid/front/test.webp', info: card }
  await page.route('**/api/cards/search?*', route => route.fulfill({ json: { cards: [hit], total: 1, more: false } }))
  const catalogRequests: string[] = []
  page.on('request', request => {
    if (new URL(request.url()).pathname === '/api/cards/delver') catalogRequests.push(request.url())
  })
  await page.goto('/')
  await page.getByRole('searchbox').fill(first.name)
  await page.getByRole('searchbox').press('Enter')
  await page.getByRole('button', { name: card.name, exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Kortos informacija' })
  await expect(dialog.getByRole('img', { name: 'Manos kaina: {U}' })).toBeVisible()
  for (const face of [first, second]) {
    await expect(dialog.getByRole('img', { name: face.name, exact: true })).toHaveAttribute('src', face.image)
    const details = dialog.locator('section').filter({ has: page.getByRole('heading', { name: new RegExp('^' + face.name) }) })
    for (const detail of [face.type, face.text, face.power + '/' + face.toughness, 'Iliustracija: ' + face.artist]) {
      await expect(details.getByText(detail, { exact: true })).toBeVisible()
    }
  }
  expect(catalogRequests).toEqual([])
})
