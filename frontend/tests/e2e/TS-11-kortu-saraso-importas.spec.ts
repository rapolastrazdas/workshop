// Playwright: TS-11 Kortų sąrašo importas.
// test.describe('TS-11 Kortų sąrašo importas', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-075 · TS-11 · E · planuojamas
// Įvestis: Importas su neatpažintomis eilutėmis
// Laukiama: Atidaromas L-07: atpažintos kortos jau įrašytos, neatpažintos – redaguojamame lauke;
//   „Importuoti pataisytas“ jas importuoja; „Uždaryti“ ir „×“ praleidžia
// test('TA-075 FR-09 L-07: …')

// TA-076 · TS-11 · I + E · planuojamas
// Įvestis: Sėkmingas importas
// Laukiama: MSG-18 su importuotų kortų skaičiumi
// test('TA-076 FR-09 MSG-18: …')

// TA-078 · TS-11 · E · planuojamas
// Įvestis: Importo langai
// Laukiama: Yra tik teksto laukas, failo įkėlimo lauko nėra
// test('TA-078 NFR-10: …')

export {}
