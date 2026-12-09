import { expect, test } from '@playwright/test'
import { deckPath, existingCard, recommendationDeck } from '../fixtures/recommendation-deck'

test('TA-093 TA-104 TA-105 TA-106 TA-107 TA-108 TA-109 TA-228 FR-29 FR-30 NFR-52 UI-03 NI-11.4 NI-22.5: ryšių kryptis, būsenos ir perskaičiavimas', async ({ page }) => {
  await recommendationDeck(page)
  const reader = { ...existingCard, oracle_id: 'reader', name: 'Clue Reader', quantity: 1 }
  const land = { ...reader, oracle_id: 'land', name: 'Mana Source', mana_cost: '', is_land: true }
  const maybe = { ...existingCard, list_name: 'maybeboard', quantity: 2 }
  let cards = [existingCard, reader, land, maybe]
  const deck = () => ({ id: 16, name: 'Sąveikos', colors: [], colors_known: true, card_count: cards.length, cards })
  const ability = 'Sacrifice a Clue.'
  const link = (id: string, text: string, mana = false) => ({
    oracle_id: id, mana, pairs: mana
      ? [{ source_ability: text, target_ability: '', target_is_casting_cost: true, mana }]
      : [
          { source_ability: text, target_ability: ability, mana },
          { source_ability: '', source_is_body: true, target_ability: ' ', mana },
        ],
  })
  const links = () => cards.filter(card => card.oracle_id !== 'reader' && card.list_name === 'main').map(card =>
    link(card.oracle_id, card === land ? 'Add {G}.' : 'Create a Clue.', card === land))
  const detail = () => ({
    oracle_id: 'reader', status: cards.length === 1 ? 'isolated' : 'connected',
    enabled_by_count: cards.includes(existingCard) ? 1 : 0, enables_count: 0,
    enables: [], enabled_by: links(), abilities: [
      { ability_text: ability, needs_other_cards: true, works: cards.includes(existingCard) },
      { ability_text: 'Flying', needs_other_cards: false, works: true },
    ],
  })
  await page.route('**' + deckPath, route => route.fulfill({ json: deck() }))
  await page.route('**' + deckPath + '/synergy', route => route.fulfill({ json: { cards: [detail()] } }))
  await page.route('**' + deckPath + '/synergy/cards/reader', route => route.fulfill({ json: detail() }))
  await page.route('**' + deckPath + '/synergy/cards/' + existingCard.oracle_id, route => route.fulfill({
    json: { oracle_id: existingCard.oracle_id, status: 'connected', enabled_by_count: 0, enables_count: 1 },
  }))
  await page.route('**' + deckPath + '/recommendations/additions', route => route.fulfill({
    json: { analyzable: true, recommendations: [] },
  }))
  await page.route('**/api/cards/reader', route => route.fulfill({ json: { name: reader.name, faces: [] } }))
  await page.route('**' + deckPath + '/cards/*', route => {
    cards = cards.filter(card => !route.request().url().endsWith('/' + card.oracle_id))
    return route.fulfill({ json: deck() })
  })
  await page.goto('/kalades/16')
  const row = page.getByRole('listitem').filter({ has: page.getByRole('button', { name: reader.name, exact: true }) })
  await expect(row).toContainText('↙ Įgalinama: 1')
  await row.getByRole('button', { name: reader.name }).click()
  const dialog = page.getByRole('dialog')
  const explanations = dialog.getByRole('region', { name: 'Kortų sąveikos' })
  const statistics = /tikimyb|panašum|koreliacij|%|\d+[.,]\d+/i
  const incoming = dialog.getByRole('region', { name: 'Įgalinama', exact: true })
  await expect(incoming.getByRole('heading', { name: 'Įgalinama (1)', exact: true })).toBeVisible()
  await expect(incoming.getByRole('listitem').first().getByText('3×', { exact: true })).toBeVisible()
  await expect(incoming.getByRole('listitem').first().getByRole('img', { name: 'Manos kaina: {3}' })).toBeVisible()
  await expect(incoming.getByRole('listitem').first()).toContainText('„Create a Clue.“ → „Sacrifice a Clue.“')
  await expect(incoming.getByRole('listitem').first()).toContainText('Kortos savybės → Gebėjimo tekstas nepateiktas')
  await expect(incoming.getByRole('listitem').last().getByText('· mana', { exact: true })).toBeVisible()
  await expect(incoming.getByRole('listitem').last()).toContainText('„Add {G}.“ → Kortos manos kaina')
  await expect(incoming).not.toContainText('„“')
  const outgoing = dialog.getByRole('region', { name: 'Įgalina', exact: true })
  await expect(outgoing.getByRole('heading', { name: 'Įgalina (0)', exact: true })).toBeVisible()
  await expect(outgoing).toContainText('Susijusių kortų nėra.')
  await expect(dialog).toContainText('„Flying“ – veikia savarankiškai.')
  await expect(explanations).not.toContainText(statistics)
  await dialog.getByRole('button', { name: 'Uždaryti langą' }).click()
  for (const card of [existingCard, land]) {
    const source = page.getByRole('listitem')
      .filter({ has: page.getByRole('button', { name: card.name!, exact: true }) })
      .filter({ hasNot: page.getByRole('button', { name: 'Rasti vietą' }) })
    await source.getByRole('button', { name: 'Pašalinti' }).click()
    await expect(source).toHaveCount(0)
  }
  await expect(row).toContainText('↙ Įgalinama: 0')
  await row.getByRole('button', { name: reader.name }).click()
  await expect(dialog).toContainText('Ši korta nesąveikauja su kitomis kaladės kortomis.')
  await expect(dialog).toContainText('Kaladėje nėra šią kortą įgalinančių kortų.')
  await expect(explanations).not.toContainText(statistics)
  await dialog.getByRole('link', { name: 'Siūlyti kortas' }).click()
  await expect(page.getByRole('complementary', { name: 'Siūlomos kortos' })).toBeVisible()
})

test('NI-22: nepasiekiama analizė nerodoma kaip nulis ryšių', async ({ page }) => {
  await recommendationDeck(page)
  await page.route('**' + deckPath + '/synergy', route => route.fulfill({ status: 503, json: {} }))
  await page.goto('/kalades/16')
  await expect(page.getByText('Kortų sąveikų analizė šiuo metu nepasiekiama.')).toBeVisible()
  await expect(page.getByText('↙ Įgalinama: —')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Padidinti kiekį' })).toBeEnabled()
})
