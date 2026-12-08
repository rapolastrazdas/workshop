// Playwright: TS-20 Kaladės išgryninimas.
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju.
import { expect, test, type Page } from '@playwright/test'
import { previewDeckEdit, type DeckCard, type DeckDetail } from '../../src/decks'
import type { Communities } from '../../src/purification'

const user = { id: 1, email: 'ni20@example.com' }
const deckPath = '/api/decks/20'
const card = (oracle_id: string, name: string, quantity: number, is_land = false): DeckCard => ({
  oracle_id, name, quantity, is_land, list_name: 'main', mana_cost: is_land ? '' : '{1}', mana_value: is_land ? 0 : 1,
})
const alpha = card('alpha', 'Alpha Angel', 2)
const beta = card('beta', 'Beta Bishop', 1)
const gamma = card('gamma', 'Gamma Golem', 3)
const lone = card('lone', 'Lone Lancer', 2)
const plains = card('plains', 'Plains', 5, true)
const deckCards = [alpha, beta, gamma, lone, plains]

const twoCommunities: Communities = {
  analyzable: true, k: 3, communities: [
    { number: 1, size: 3, cards: ['alpha', 'beta', 'x'], top_cards: ['alpha', 'beta'], removals: [
      { oracle_id: 'lone', reason: 'Neturi ryšių su kitomis kaladės kortomis.' },
      { oracle_id: 'gamma', reason: 'Priklauso potinkliui 2.', image: 'https://cards.scryfall.io/normal/front/gamma.jpg' },
    ] },
    { number: 2, size: 3, cards: ['gamma', 'beta', 'y'], top_cards: ['gamma', 'beta'], removals: [
      { oracle_id: 'lone', reason: 'Neturi ryšių su kitomis kaladės kortomis.' },
      { oracle_id: 'alpha', reason: 'Nepriklauso jokiam sinergijų potinkliui.' },
    ] },
  ],
}

async function purificationDeck(page: Page, communities: Communities, cards: DeckCard[] = deckCards) {
  let deck: DeckDetail = {
    id: 20, name: 'Išgryninama kaladė', colors: [], colors_known: true, cards,
    card_count: cards.reduce((sum, row) => sum + (row.list_name === 'main' ? row.quantity : 0), 0),
  }
  const patches: unknown[] = []
  await page.addInitScript(sessionUser => {
    sessionStorage.setItem('workshop.session', JSON.stringify({
      access_token: 'test-session', expires_at: Date.now() / 1000 + 3600, user: sessionUser,
    }))
  }, user)
  await page.route('**/api/auth/me', route => route.fulfill({ json: user }))
  await page.route('**' + deckPath, route => route.fulfill({ json: deck }))
  await page.route('**' + deckPath + '/synergy', route => route.fulfill({ json: { analyzable: true, cards: [] } }))
  await page.route('**' + deckPath + '/communities', route => route.fulfill({ json: communities }))
  await page.route('**' + deckPath + '/cards', route => {
    expect(route.request().method()).toBe('PATCH')
    const body = route.request().postDataJSON() as { action: 'remove' | 'move'; oracle_ids: string[] }
    patches.push(body)
    for (const id of body.oracle_ids) {
      const row = deck.cards.find(item => item.oracle_id === id && item.list_name === 'main')!
      deck = previewDeckEdit(deck, row, 'main', body.action)
    }
    return route.fulfill({ json: deck })
  })
  await page.route('https://cards.scryfall.io/**', route => route.fulfill({
    contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg"/>',
  }))
  await page.route('https://svgs.scryfall.io/card-symbols/*.svg', route => route.fulfill({
    contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg"/>',
  }))
  await page.goto('/kalades/20')
  await page.getByRole('button', { name: 'Išgryninti kaladę' }).click()
  return { patches, dialog: page.getByRole('dialog', { name: 'Išgryninti kaladę' }), read: () => deck }
}

test('TA-134 FR-28 MSG-29 MSG-31 MSG-41: vienas potinklis, nė vieno ir kaladė be pagrindinių kortų', async ({ page }) => {
  const one: Communities = { ...twoCommunities, message: 'Kaladė jau vientisa: rastas tik vienas sinergijų potinklis.',
    communities: twoCommunities.communities.slice(0, 1) }
  const { dialog } = await purificationDeck(page, one)
  await expect(dialog.getByText('Kaladė jau vientisa: rastas tik vienas sinergijų potinklis.')).toBeVisible()
  await expect(dialog.getByText('Alpha Angel, Beta Bishop')).toBeVisible()
  await dialog.getByRole('radio', { name: /Potinklis 1/ }).check()
  await expect(dialog.getByRole('checkbox')).toHaveCount(2)
  await expect(dialog.getByText('Priklauso potinkliui 2.')).toBeVisible()
  await expect(dialog.getByText('Plains')).toHaveCount(0)
  await expect(dialog.locator('.suggestion-image')).toHaveAttribute('src', 'https://cards.scryfall.io/normal/front/gamma.jpg')

  await page.unrouteAll({ behavior: 'ignoreErrors' })
  await purificationDeck(page, { analyzable: true, k: 3, communities: [],
    message: 'Sinergijų potinklių nerasta: kaladės kortos per mažai susijusios.' })
  await expect(page.getByRole('dialog').getByText('Sinergijų potinklių nerasta: kaladės kortos per mažai susijusios.'))
    .toBeVisible()
  await expect(page.getByRole('dialog').getByRole('radio')).toHaveCount(0)

  await page.unrouteAll({ behavior: 'ignoreErrors' })
  await purificationDeck(page, { analyzable: false, communities: [],
    message: 'Kaladės analizei reikia bent vienos pagrindinės kortos.' }, [])
  await expect(page.getByRole('dialog').getByText('Kaladės analizei reikia bent vienos pagrindinės kortos.')).toBeVisible()
})

test('TA-135 FR-28 FR-16 L-16: pažymėtų kortų visos kopijos išimamos arba perkeliamos viena užklausa', async ({ page }) => {
  const { dialog, patches, read } = await purificationDeck(page, twoCommunities)
  await expect(dialog.getByRole('radio')).toHaveCount(2)
  await dialog.getByRole('radio', { name: /Potinklis 2/ }).check()
  const checkboxes = dialog.getByRole('checkbox')
  await expect(checkboxes).toHaveCount(2)
  for (const box of await checkboxes.all()) await expect(box).not.toBeChecked()
  await expect(dialog.getByRole('button', { name: 'Išimti' })).toBeDisabled()

  // Pasirinkus kitą potinklį žymės išvalomos; bendra korta „Beta Bishop“ nesiūloma.
  await dialog.getByRole('button', { name: 'Žymėti visas' }).click()
  for (const box of await checkboxes.all()) await expect(box).toBeChecked()
  await dialog.getByRole('radio', { name: /Potinklis 1/ }).check()
  for (const box of await checkboxes.all()) await expect(box).not.toBeChecked()
  await expect(dialog.getByRole('checkbox', { name: /Beta Bishop/ })).toHaveCount(0)

  await dialog.getByRole('button', { name: 'Žymėti visas' }).click()
  await dialog.getByRole('button', { name: 'Perkelti į svarstomas' }).click()
  await expect(dialog).toHaveCount(0)
  expect(patches).toEqual([{ action: 'move', oracle_ids: ['lone', 'gamma'] }])
  const maybeboard = page.locator('.maybeboard-panel')
  await expect(maybeboard).toContainText('Lone Lancer')
  await expect(maybeboard).toContainText('Gamma Golem')
  expect(read().cards.filter(row => row.list_name === 'maybeboard').map(row => [row.oracle_id, row.quantity]))
    .toEqual([['lone', 2], ['gamma', 3]])

  await page.getByRole('button', { name: 'Išgryninti kaladę' }).click()
  const again = page.getByRole('dialog', { name: 'Išgryninti kaladę' })
  await again.getByRole('radio', { name: /Potinklis 2/ }).check()
  await expect(again.getByRole('checkbox')).toHaveCount(1)        // jau perkelta korta nebesiūloma
  await again.getByRole('checkbox', { name: /Alpha Angel/ }).check()
  await again.getByRole('button', { name: 'Išimti' }).click()
  expect(patches.at(-1)).toEqual({ action: 'remove', oracle_ids: ['alpha'] })
  await expect(page.locator('.editor-main')).not.toContainText('Alpha Angel')
  expect(read().cards.some(row => row.oracle_id === 'alpha')).toBe(false)
})

test('TA-135 FR-16: nepavykus išsaugoti, pakeitimas atšaukiamas', async ({ page }) => {
  const { dialog } = await purificationDeck(page, twoCommunities)
  await page.route('**' + deckPath + '/cards', route => route.fulfill({ status: 500, json: { detail: 'klaida' } }))
  await dialog.getByRole('radio', { name: /Potinklis 1/ }).check()
  await dialog.getByRole('checkbox', { name: /Gamma Golem/ }).check()
  await dialog.getByRole('button', { name: 'Išimti' }).click()
  await expect(page.getByText('Pakeitimo išsaugoti nepavyko, jis atšauktas. Bandykite dar kartą.')).toBeVisible()
  await expect(page.locator('.editor-main')).toContainText('Gamma Golem')
})
