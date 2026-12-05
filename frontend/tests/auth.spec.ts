import { test, expect, type Page } from '@playwright/test'

const password = 'PatikimasSlaptazodis9!'
const email = () => `ni01-${Date.now()}-${Math.random().toString(16).slice(2)}@example.com`

async function register(page: Page, address: string) {
  await page.goto('/registracija')
  await page.getByLabel('El. paštas', { exact: true }).fill(address)
  await page.getByLabel('Slaptažodis', { exact: true }).fill(password)
  await page.getByLabel('Pakartokite slaptažodį', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Registruotis', exact: true }).click()
  await expect(page).toHaveURL(/\/mano-kalades$/)
}

test('TA-001 TA-010 TA-012 TA-016 TA-219 NI-01.1 NI-01.5 NI-01.6 NI-01.7 NI-01.9: registration, reload, logout and login', async ({ page }) => {
  const address = email()
  await page.goto('/')
  await expect(page.getByRole('link', { name: 'Registruotis', exact: true })).toBeVisible()
  await register(page, address)
  await expect(page.getByRole('heading', { name: 'Mano kaladės' })).toBeVisible()
  await expect(page.getByText('Dar neturite kaladžių.', { exact: false })).toBeVisible()
  await expect(page.getByText(address, { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Šalinti paskyrą' })).toBeEnabled()
  await page.reload()
  await expect(page.getByRole('button', { name: 'Atsijungti', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Atsijungti', exact: true }).click()
  await expect(page).toHaveURL(/\/$/)
  expect(await page.evaluate(() => sessionStorage.getItem('workshop.session'))).toBeNull()
  await page.goto('/mano-kalades')
  await expect(page).toHaveURL(/\/prisijungimas$/)
  await page.getByLabel('El. paštas', { exact: true }).fill(address)
  await page.getByLabel('Slaptažodis', { exact: true }).fill('wrong-password')
  await page.getByRole('button', { name: 'Prisijungti', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Neteisingas el. pašto adresas arba slaptažodis.')
  await page.getByLabel('Slaptažodis', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Prisijungti', exact: true }).click()
  await expect(page).toHaveURL(/\/mano-kalades$/)
})

test('TA-002 TA-004 TA-005 NI-01.2 NI-01.3: field validation and duplicate email', async ({ page }) => {
  const address = email()
  await page.goto('/registracija')
  await page.getByLabel('El. paštas', { exact: true }).fill('invalid')
  await page.getByLabel('Slaptažodis', { exact: true }).fill('12345678')
  await page.getByLabel('Pakartokite slaptažodį', { exact: true }).fill('different')
  await page.getByRole('button', { name: 'Registruotis', exact: true }).click()
  await expect(page.locator('#email-error')).toBeVisible()
  await expect(page.locator('#password-error')).toBeVisible()
  await expect(page.locator('#confirmation-error')).toBeVisible()
  await register(page, address)
  await page.getByRole('button', { name: 'Atsijungti', exact: true }).click()
  await expect(page).toHaveURL(/\/$/)
  await page.goto('/registracija')
  await page.getByLabel('El. paštas', { exact: true }).fill(address)
  await page.getByLabel('Slaptažodis', { exact: true }).fill(password)
  await page.getByLabel('Pakartokite slaptažodį', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Registruotis', exact: true }).click()
  await expect(page.locator('#email-error')).toHaveText('Šis el. paštas jau užregistruotas.')
})

test('TA-006 MSG-01 UI-31: empty registration shows all required field errors without sending a request', async ({ page }) => {
  const submissions: string[] = []
  await page.route('**/api/auth/register', route => {
    submissions.push(route.request().method())
    return route.fulfill({ status: 422 })
  })
  await page.goto('/registracija')
  await page.getByRole('button', { name: 'Registruotis', exact: true }).click()
  for (const field of ['email', 'password', 'confirmation']) {
    const error = page.locator('#' + field + '-error')
    await expect(error).toBeVisible()
    await expect(error).toHaveText('Užpildykite šį lauką.')
    await expect(page.locator('[aria-describedby="' + field + '-error"]')).toHaveAttribute('aria-invalid', 'true')
  }
  expect(submissions).toEqual([])
})

test('TA-017 NI-01.8: guest deck URLs require sign-in', async ({ page }) => {
  const deckRequests: string[] = []
  page.on('request', request => {
    if (new URL(request.url()).pathname.startsWith('/api/decks')) deckRequests.push(request.url())
  })
  for (const url of ['/mano-kalades', '/kalades/123', '/decks', '/decks/123']) {
    await page.goto(url)
    await expect(page).toHaveURL(/\/prisijungimas$/)
    await expect(page.getByRole('heading', { name: 'Prisijungimas' })).toBeVisible()
    await expect(page.getByText('Norėdami peržiūrėti kalades, prisijunkite.', { exact: true })).toBeVisible()
  }
  expect(deckRequests).toEqual([])
})

test('TA-220 NI-01.10: expired session on opening the home page', async ({ page }) => {
  await register(page, email())
  await page.evaluate(() => {
    const session = JSON.parse(sessionStorage.getItem('workshop.session')!)
    session.expires_at = Math.floor(Date.now() / 1000) - 1
    sessionStorage.setItem('workshop.session', JSON.stringify(session))
  })
  await page.goto('/')
  await expect(page).toHaveURL(/\/prisijungimas$/)
  await expect(page.getByText('Sesija baigėsi. Prisijunkite iš naujo.', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => sessionStorage.getItem('workshop.session'))).toBeNull()
})

test('TA-220 NI-01.10: session expires while page stays open', async ({ page }) => {
  await register(page, email())
  await page.evaluate(() => {
    const session = JSON.parse(sessionStorage.getItem('workshop.session')!)
    session.expires_at = Math.floor(Date.now() / 1000) + 2
    sessionStorage.setItem('workshop.session', JSON.stringify(session))
  })
  await page.reload()
  await expect(page).toHaveURL(/\/prisijungimas$/, { timeout: 7000 })
  await expect(page.getByText('Sesija baigėsi. Prisijunkite iš naujo.', { exact: true })).toBeVisible()
})

test('TA-020 UI-08: signed-in users are redirected from login and registration', async ({ page }) => {
  await register(page, email())
  for (const path of ['/login', '/register', '/prisijungimas', '/registracija']) {
    await page.goto(path)
    await expect(page).toHaveURL(/\/mano-kalades$/)
    await expect(page.getByRole('heading', { name: 'Mano kaladės', exact: true })).toBeVisible()
  }
})

test('TA-025 NFR-62: session redirects when the account is removed by another client', async ({ page }) => {
  await register(page, email())
  const token = await page.evaluate(() => JSON.parse(sessionStorage.getItem('workshop.session')!).access_token)
  expect((await page.request.delete('/api/account', { headers: { Authorization: `Bearer ${token}` }, data: { password } })).status()).toBe(200)
  await page.goto('/kalades/123')
  await expect(page).toHaveURL(/\/prisijungimas$/)
  await expect(page.getByText('Sesija baigėsi. Prisijunkite iš naujo.', { exact: true })).toBeVisible()
})

test('registration fits a phone screen', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto('/registracija')
  await expect(page.getByRole('button', { name: 'Registruotis', exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})
