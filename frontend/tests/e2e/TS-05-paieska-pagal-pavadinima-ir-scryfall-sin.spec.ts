// Playwright: TS-05 Paieška pagal pavadinimą ir „Scryfall“ sintaksę.
// test.describe('TS-05 Paieška pagal pavadinimą ir „Scryfall“ sintaksę', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-032 · TS-05 · I + E · planuojamas
// Įvestis: Užklausa su 200 rezultatų
// Laukiama: Rodomi 8, užrašas „Rodoma 8 iš 200 kortų“, „Rodyti daugiau (192)“ prideda 24; pasiekus
//   175-ą rezultatą gaunamas kitas „Scryfall“ puslapis
// test('TA-032 FR-18 L-01: …')

// TA-033 · TS-05 · I + E · planuojamas
// Įvestis: „Scryfall“ grąžina 404 (nieko nerasta)
// Laukiama: MSG-25 rezultatų vietoje
// test('TA-033 FR-18 MSG-25 UI-34: …')

import { expect, test } from '@playwright/test'

test('TA-038 FR-18 FR-19 FR-20: svečias gali naudoti visus tris paieškos režimus', async ({ page }) => {
  const scenarios = [
    { mode: 'syntax', label: 'Sintaksė', query: 't:instant', result: 'Opt' },
    { mode: 'natural', label: 'Natūrali kalba', query: 'draw a card', result: 'Consider' },
    { mode: 'similar', label: 'Panašios kortos', query: 'Lightning Bolt', result: 'Chain Lightning' },
  ]
  const requests: string[] = []
  await page.route('**/api/cards/search?*', route => {
    const request = route.request()
    const params = new URL(request.url()).searchParams
    const mode = params.get('mode')
    const scenario = scenarios.find(item => item.mode === mode)
    if (!scenario) throw new Error(`Unexpected search mode: ${mode}`)
    expect(request.headers().authorization).toBeUndefined()
    expect(params.get('q')).toBe(scenario.query)
    requests.push(scenario.mode)
    return route.fulfill({ json: {
      cards: [{ id: mode, name: scenario.result, type: 'Instant', image: null }],
      total: 1, more: false,
    } })
  })

  await page.goto('/')
  await expect(page.getByRole('link', { name: 'Prisijungti', exact: true })).toBeVisible()
  for (const { label, query, result } of scenarios) {
    await page.getByRole('button', { name: label }).click()
    const input = page.getByRole('searchbox')
    await input.fill(query)
    await input.press('Enter')
    await expect(page.getByRole('button', { name: result, exact: true })).toBeVisible()
  }
  expect(requests).toEqual(scenarios.map(scenario => scenario.mode))
})
