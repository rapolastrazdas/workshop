// Playwright: TS-03 Atsijungimas ir sesijos pabaiga.
// test.describe('TS-03 Atsijungimas ir sesijos pabaiga', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-016 · TS-03 · E · planuojamas
// Įvestis: Prisijungęs naudotojas spaudžia „Atsijungti“
// Laukiama: Žetonas pašalinamas iš naršyklės, užklausa į serverį nesiunčiama (tikrinama tinklo
//   įrašu), atidaromas L-01, antraštėje „Prisijungti“ ir „Registruotis“
// test('TA-016 FR-03 UI-11: …')

// TA-017 · TS-03 · E · planuojamas
// Įvestis: Svečias atidaro `/decks` ir `/decks/1`
// Laukiama: Nukreipiama į L-03, rodomas MSG-08, į API nesikreipiama
// test('TA-017 FR-04 MSG-08: …')

// TA-018 · TS-03 · I + E · planuojamas
// Įvestis: Žetonas pasibaigęs, naudotojas prideda kortą
// Laukiama: Serveris grąžina 401, žetonas pašalinamas, nukreipiama į L-03, rodomas MSG-07
// test('TA-018 FR-04 MSG-07: …')

// TA-020 · TS-03 · E · planuojamas
// Įvestis: Prisijungęs naudotojas atidaro `/register` ir `/login`
// Laukiama: Atidaromas L-04
// test('TA-020 UI-08: …')

export {}
