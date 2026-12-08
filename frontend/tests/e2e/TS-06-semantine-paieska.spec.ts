// Playwright: TS-06 Semantinė paieška.
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })
import { expect, test } from '@playwright/test'

const hint = 'Aprašykite efektą angliškai, pvz., draw a card when a creature dies'

test.describe('TS-06 Semantinė paieška', () => {
  // TA-042 · TS-06 · I + E · planuojamas
  // Įvestis: Rezultato elementas
  // Laukiama: Rodomas artimiausios būsenos gebėjimo originalus tekstas
  test('TA-042 FR-19 L-01 NI-14.4: rezultate rodomas atitikusio gebėjimo tekstas', async ({ page }) => {
    const requests: URLSearchParams[] = []
    await page.route('**/api/cards/search?*', route => {
      requests.push(new URL(route.request().url()).searchParams)
      return route.fulfill({ json: { cards: [{
        id: 'blood-artist', name: 'Midnight Reaper', type: 'Creature — Zombie Knight', image: null,
        match_text: 'Whenever a nontoken creature you control dies, Midnight Reaper deals 1 damage to you and you draw a card.',
      }], total: 1, more: false } })
    })
    await page.goto('/')
    const query = page.getByRole('searchbox')
    await query.fill('draw a card when a creature dies')
    await query.press('Enter')
    const hit = page.locator('.search-results li')
    await expect(hit).toHaveCount(1)
    await expect(hit.getByRole('button', { name: 'Midnight Reaper', exact: true })).toBeVisible()
    await expect(hit.getByText('Whenever a nontoken creature you control dies', { exact: false })).toBeVisible()
    expect(requests).toHaveLength(1)
    expect(requests[0].get('mode')).toBe('natural')
    expect(requests[0].get('q')).toBe('draw a card when a creature dies')
    await expect(query).toHaveValue('draw a card when a creature dies')
  })

  // TA-044 · TS-06 · E · planuojamas
  // Įvestis: Atidaromas L-01
  // Laukiama: Numatytasis režimas „Natūrali kalba“, užuomina „Aprašykite efektą angliškai, pvz., draw
  //   a card when a creature dies“
  test('TA-044 UI-06 UI-38 NI-14.1: numatytasis režimas „Natūrali kalba“ su užuomina', async ({ page }) => {
    await page.goto('/')
    const modes = page.getByRole('group', { name: 'Paieškos režimas' })
    await expect(modes.getByRole('button', { name: 'Natūrali kalba' })).toHaveAttribute('aria-pressed', 'true')
    await expect(modes.getByRole('button', { name: 'Sintaksė' })).toHaveAttribute('aria-pressed', 'false')
    await expect(modes.getByRole('button', { name: 'Panašios kortos' })).toBeVisible()
    const query = page.getByRole('searchbox')
    await expect(query).toHaveAttribute('placeholder', hint)
    await expect(query).toHaveAttribute('maxlength', '200')
    await modes.getByRole('button', { name: 'Sintaksė' }).click()
    await expect(query).toHaveAttribute('maxlength', '950')
    await page.reload()
    await expect(modes.getByRole('button', { name: 'Sintaksė' })).toHaveAttribute('aria-pressed', 'true')
  })
})
