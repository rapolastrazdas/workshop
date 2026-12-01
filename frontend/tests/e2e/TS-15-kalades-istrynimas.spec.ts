// Playwright: TS-15 Kaladės ištrynimas.
// test.describe('TS-15 Kaladės ištrynimas', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-100 · TS-15 · E · planuojamas
// Įvestis: Spaudžiama „Ištrinti kaladę“
// Laukiama: L-09 pagal 29 lentelę (pavadinimas, tekstas su kaladės pavadinimu, raudonas „Ištrinti“)
// test('TA-100 MSG-23 UI-36 UI-37: …')

// TA-101 · TS-15 · I + E · planuojamas
// Įvestis: Patvirtinama
// Laukiama: Kaladė ir jos sudėtis pašalintos; atidaromas L-04 su MSG-24
// test('TA-101 FR-11 NFR-05 MSG-24: …')

// TA-103 · TS-15 · E · planuojamas
// Įvestis: „Atšaukti“, „×“, Esc
// Laukiama: Kaladė lieka
// test('TA-103 L-09: …')

export {}
