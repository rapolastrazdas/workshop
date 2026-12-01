// Playwright: TS-01 Registracija.
// test.describe('TS-01 Registracija', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-001 · TS-01 · I + E · planuojamas
// Įvestis: „  Jonas@Test.LT “, slaptažodis „slaptazodis1“ du kartus
// Laukiama: 201; DB įrašytas „jonas@test.lt“; išduotas žetonas; atidaromas „Mano kaladės“ su MSG-12
// test('TA-001 FR-01 FR-06 MSG-12: …')

// TA-004 · TS-01 · I + E · planuojamas
// Įvestis: Nesutampantys slaptažodžiai
// Laukiama: MSG-04 raudonu tekstu po lauku „Pakartokite slaptažodį“, laukas su raudonu rėmeliu,
//   forma nepateikiama
// test('TA-004 FR-01 MSG-04 UI-31: …')

// TA-006 · TS-01 · E · planuojamas
// Įvestis: Pateikiama forma su tuščiais laukais
// Laukiama: MSG-01 prie kiekvieno tuščio lauko, užklausa į serverį nesiunčiama
// test('TA-006 MSG-01 UI-31: …')

export {}
