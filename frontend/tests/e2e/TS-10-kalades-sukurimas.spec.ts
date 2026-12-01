// Playwright: TS-10 Kaladės sukūrimas.
// test.describe('TS-10 Kaladės sukūrimas', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-064 · TS-10 · I + E · planuojamas
// Įvestis: 100 ir 101 simbolio pavadinimas
// Laukiama: 100 priimama; 101 – MSG-14
// test('TA-064 FR-07 MSG-14: …')

// TA-065 · TS-10 · E · planuojamas
// Įvestis: Pavadinimas ir kortų sąrašas
// Laukiama: Kortos importuotos, kaladė atsiranda „Mano kaladės“, atidaromas redaktorius
// test('TA-065 FR-07 FR-09: …')

// TA-066 · TS-10 · E · planuojamas
// Įvestis: „Atšaukti“, „×“, Esc
// Laukiama: Kaladė nesukurta
// test('TA-066 L-06 UI-14: …')

export {}
