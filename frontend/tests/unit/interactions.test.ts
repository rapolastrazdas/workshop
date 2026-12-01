// Playwright be naršyklės (projektas unit): TS-16 Kortų sąveikų paaiškinimas.
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-104 · TS-16 · V + E · neįgyvendinta
// Įvestis: Grafo JSON su ryšiais A → B
// Laukiama: Skiltys „Įgalina“ ir „Įgalinama“; po kiekviena korta eilutė „„{A gebėjimas}“ → „{B
//   gebėjimas}““ su originaliais tekstais
// test('TA-104 FR-30: …')

// TA-105 · TS-16 · V · neįgyvendinta
// Įvestis: Grafas su manos ryšiais
// Laukiama: Manos ryšiai po įprastų, su žyma „mana“
// test('TA-105 FR-30: …')

// TA-106 · TS-16 · V + E · neįgyvendinta
// Įvestis: Atsieta korta; savarankiška; kortai reikia įgalinančių, bet jų nėra
// Laukiama: MSG-34; MSG-32; MSG-33 su nuoroda „Siūlyti kortas“
// test('TA-106 FR-30 MSG-32 MSG-33 MSG-34: …')

// TA-107 · TS-16 · V · neįgyvendinta
// Įvestis: Korta su keliais gebėjimais, kurių tik vienam reikia kitų kortų
// Laukiama: MSG-37 su gebėjimo tekstu ir MSG-38
// test('TA-107 FR-30 MSG-37 MSG-38: …')

// TA-108 · TS-16 · V · neįgyvendinta
// Įvestis: Visi paaiškinimų tekstai
// Laukiama: Nėra statistinių terminų (draudžiamų žodžių sąrašas: „tikimybė“, „panašumas“,
//   „koreliacija“, „%“, dešimtainiai skaičiai)
// test('TA-108 NFR-64 UI-03: …')

export {}
