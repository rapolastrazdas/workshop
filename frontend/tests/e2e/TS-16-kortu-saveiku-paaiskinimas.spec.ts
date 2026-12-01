// Playwright: TS-16 Kortų sąveikų paaiškinimas.
// test.describe('TS-16 Kortų sąveikų paaiškinimas', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-104 · TS-16 · V + E · neįgyvendinta
// Įvestis: Grafo JSON su ryšiais A → B
// Laukiama: Skiltys „Įgalina“ ir „Įgalinama“; po kiekviena korta eilutė „„{A gebėjimas}“ → „{B
//   gebėjimas}““ su originaliais tekstais
// test('TA-104 FR-30: …')

// TA-106 · TS-16 · V + E · neįgyvendinta
// Įvestis: Atsieta korta; savarankiška; kortai reikia įgalinančių, bet jų nėra
// Laukiama: MSG-34; MSG-32; MSG-33 su nuoroda „Siūlyti kortas“
// test('TA-106 FR-30 MSG-32 MSG-33 MSG-34: …')

// TA-109 · TS-16 · E · neįgyvendinta
// Įvestis: Pakeičiama kaladė, atidaromas tos pačios kortos langas
// Laukiama: Sąveikos perskaičiuotos
// test('TA-109 FR-29 FR-30: …')

export {}
