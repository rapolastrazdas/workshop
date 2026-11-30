// Playwright: TS-17 Kortų pridėjimo rekomendacijos ir pagrindimas.
// test.describe('TS-17 Kortų pridėjimo rekomendacijos ir pagrindimas', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-117 · TS-17 · I + E · neįgyvendinta
// Įvestis: Gautos rekomendacijos, nieko nepaspaudžiama; po to spaudžiama „Pridėti“
// Laukiama: Kaladė nepakito (palyginamas `GET` prieš ir po); paspaudus pridėta 1 kopija, išsaugota,
//   likusios rekomendacijos perskaičiuotos; atmetimo mygtuko nėra
// test('TA-117 FR-27 NFR-92: …')

// TA-118 · TS-17 · E · neįgyvendinta
// Įvestis: Atidarytas skydelis
// Laukiama: Skydelis dešinėje, kaladės sąrašas matomas (elementai nepersidengia); „×“ uždaro;
//   mygtukas pažymėtas ✦ ir violetine spalva
// test('TA-118 UI-15 UI-18 L-13: …')

export {}
