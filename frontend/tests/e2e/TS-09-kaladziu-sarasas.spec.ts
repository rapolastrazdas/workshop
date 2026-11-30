// Playwright: TS-09 Kaladžių sąrašas.
// test.describe('TS-09 Kaladžių sąrašas', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-058 · TS-09 · I + E · planuojamas
// Įvestis: Naudotojas su 3 kaladėmis (viena su svarstomomis kitų spalvų kortomis)
// Laukiama: Kaladžių skaičius 3; kiekvienoje kortelėje pavadinimas, spalvos (tik pagal pagrindines
//   kortas, manos simboliais), pagrindinių kortų skaičius
// test('TA-058 FR-06 NFR-28: …')

// TA-059 · TS-09 · E · planuojamas
// Įvestis: Naudotojas be kaladžių
// Laukiama: MSG-12 kaladžių sąrašo vietoje
// test('TA-059 FR-06 MSG-12: …')

// TA-061 · TS-09 · E · planuojamas
// Įvestis: Paspaudžiama kaladės kortelė
// Laukiama: Atidaromas L-05
// test('TA-061 L-04: …')

// TA-062 · TS-09 · E · planuojamas
// Įvestis: „Slėpti rezultatus (N)“ / „Rodyti rezultatus (N)“; puslapio perkrovimas tame pačiame
//   skirtuke; naujas skirtukas
// Laukiama: Rezultatai paslepiami ir parodomi; pasirinkimas išlieka tame skirtuke, naujame skirtuke
//   – numatytasis; į serverį nesiunčiamas
// test('TA-062 UI-38 UI-39: …')

export {}
