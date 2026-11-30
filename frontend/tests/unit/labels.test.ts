// Playwright be naršyklės (projektas unit): TS-23 Bendrieji sąsajos reikalavimai.
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-168 · TS-23 · E + V · planuojamas
// Įvestis: Visų puslapių matomas tekstas
// Laukiama: Lietuviškas (išskyrus kortų duomenis, kurie angliški); nėra draudžiamų terminų
//   („vartotojas“, „Commander“, „Manos kreivė“, „Hipergeometrinis“); terminai iš žodyno vartojami
//   vienodai
// test('TA-168 UI-03 UI-04 UI-05 UI-25: …')

// TA-169 · TS-23 · V · planuojamas
// Įvestis: Mygtukų pavadinimų sąrašas
// Laukiama: Trumpi, iš didžiosios raidės, veiksmažodžio bendratis
// test('TA-169 UI-21: …')

export {}
