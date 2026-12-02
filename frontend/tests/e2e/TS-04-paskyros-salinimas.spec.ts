// Playwright: TS-04 Paskyros šalinimas.
// test.describe('TS-04 Paskyros šalinimas', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-021 · TS-04 · E · planuojamas
// Įvestis: Spaudžiama „Šalinti paskyrą“
// Laukiama: Atsidaro L-10: pavadinimas, tekstas ir mygtukai pagal 29 lentelę; raudonas mygtukas
//   neaktyvus, kol laukas tuščias; žymeklis lauke; Enter tuščiame lauke nieko nedaro; Esc,
//   „Atšaukti“ ir „×“ uždaro langą
// test('TA-021 MSG-10 UI-09 UI-36 UI-37: …')

// TA-022 · TS-04 · I + E · planuojamas
// Įvestis: Neteisingas slaptažodis
// Laukiama: MSG-09 po lauku; DB nieko nepašalinta
// test('TA-022 FR-05 MSG-09: …')

// TA-023 · TS-04 · I + E · planuojamas
// Įvestis: Teisingas slaptažodis; naudotojas turi 2 kalades su kortomis
// Laukiama: Pašalinamas naudotojas, jo kaladės ir kaladžių sudėtis (įrašų skaičius 0); atidaromas
//   L-01 su MSG-11
// test('TA-023 FR-05 NFR-05 NFR-74 MSG-11: …')

// TA-026 · TS-04 · E · planuojamas
// Įvestis: Šalinama su pasibaigusiu žetonu
// Laukiama: Nukreipiama į L-03 su MSG-07, niekas nepašalinta
// test('TA-026 FR-05 MSG-07: …')

export {}
