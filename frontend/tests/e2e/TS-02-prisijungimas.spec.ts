// Playwright: TS-02 Prisijungimas.
// test.describe('TS-02 Prisijungimas', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-010 · TS-02 · I + E · planuojamas
// Įvestis: Teisingas el. paštas ir slaptažodis
// Laukiama: Išduodamas žetonas, atidaromas „Mano kaladės“
// test('TA-010 FR-02: …')

// TA-012 · TS-02 · I + E · planuojamas
// Įvestis: Neteisingas slaptažodis; neegzistuojantis el. paštas
// Laukiama: Abiem atvejais vienodas būsenos kodas ir tekstas MSG-06, rodomas virš mygtuko kaip
//   formos klaida
// test('TA-012 FR-02 NFR-80 MSG-06 UI-32: …')

export {}
