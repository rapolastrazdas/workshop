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

// TA-038 · TS-05 · E · planuojamas
// Įvestis: Svečias (be žetono) ieško visais trimis režimais
// Laukiama: Visi režimai veikia
// test('TA-038 FR-18 FR-19 FR-20: …')

export {}
