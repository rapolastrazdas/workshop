import { expect, test } from '@playwright/test'

const user = { id: 1, email: 'export@example.com' }
const exported = '1 Sol Ring\n4 Plains\n\nSvarstomos\n2 Lightning Bolt'

test.beforeEach(async ({ page }) => {
  await page.addInitScript(account => sessionStorage.setItem('workshop.session', JSON.stringify({
    access_token: 'test-token', expires_at: Date.now() / 1000 + 300, user: account,
  })), user)
  await page.route('**/api/auth/me', route => route.fulfill({ json: user }))
  await page.route('**/api/decks/42', route => route.fulfill({ json: {
    id: 42, name: 'Eksporto patikra', card_count: 5, colors: [], colors_known: true, cards: [],
  } }))
})

test('TA-224 TA-099 NI-12.1 NI-12.4 NI-06.6 FR-17 MSG-22 L-12: exports and copies the read-only list', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.route('**/api/decks/42/export', route => {
    expect(route.request().method()).toBe('GET')
    return route.fulfill({ json: { text: exported } })
  })
  await page.goto('/kalades/42')
  await page.getByRole('button', { name: 'Nustatymai', exact: true }).click()
  const settings = page.getByRole('dialog', { name: 'Kaladės nustatymai' })
  const name = settings.getByRole('textbox', { name: 'Pavadinimas', exact: true })
  await name.fill('Neišsaugotas pavadinimas')
  await expect(settings.getByRole('heading', { name: 'Kaladės eksportas', exact: true })).toBeVisible()
  await expect(settings.getByText('Kortų sąrašas tekstu, kurį galima perkelti į kitą įrankį.', { exact: true })).toBeVisible()
  const open = settings.getByRole('button', { name: 'Eksportuoti', exact: true })
  await open.click()

  const dialog = page.getByRole('dialog', { name: 'Eksportas' })
  const list = dialog.getByRole('textbox', { name: 'Kortų sąrašas' })
  await expect(settings).toBeHidden()
  await expect(list).toHaveAccessibleDescription('Nukopijuokite sąrašą ir įklijuokite jį į kitą įrankį.')
  await expect(list).toHaveValue(exported)
  await expect(list).toHaveJSProperty('readOnly', true)
  await dialog.getByRole('button', { name: 'Kopijuoti', exact: true }).click()
  await expect.poll(async () => (await page.evaluate(() => navigator.clipboard.readText())).replaceAll('\r\n', '\n'))
    .toBe(exported)
  await expect(dialog.getByText('Sąrašas nukopijuotas.', { exact: true })).toBeVisible()

  await dialog.getByRole('button', { name: 'Uždaryti', exact: true }).click()
  await expect(dialog).toHaveCount(0)
  await expect(name).toHaveValue('Neišsaugotas pavadinimas')
  await expect(open).toBeFocused()
  await expect(page.getByText('Sąrašas nukopijuotas.', { exact: true })).toHaveCount(0)
  await open.click()
  await expect(dialog).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(open).toBeFocused()
})

test('a failed export can be retried from the same dialog', async ({ page }) => {
  let attempts = 0
  await page.route('**/api/decks/42/export', route => {
    if (++attempts === 1) return route.fulfill({ status: 503, json: { detail: 'Nepavyko gauti kortų duomenų.' } })
    return route.fulfill({ json: { text: exported } })
  })
  await page.goto('/kalades/42')
  await page.getByRole('button', { name: 'Nustatymai', exact: true }).click()
  await page.getByRole('button', { name: 'Eksportuoti', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Eksportas' })
  await expect(dialog.getByRole('alert')).toHaveText('Nepavyko gauti kortų duomenų.')
  await expect(dialog.getByRole('button', { name: 'Kopijuoti', exact: true })).toHaveCount(0)
  await dialog.getByRole('button', { name: 'Bandyti dar kartą' }).click()
  await expect(dialog.getByRole('textbox', { name: 'Kortų sąrašas' })).toHaveValue(exported)
})
