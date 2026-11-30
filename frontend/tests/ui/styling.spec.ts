// Playwright: TS-23 Bendrieji sąsajos reikalavimai.
// test.describe('TS-23 Bendrieji sąsajos reikalavimai', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-163 · TS-23 · E · planuojamas
// Įvestis: DI mygtukai ir paieškos režimai
// Laukiama: Turi ✦ piktogramą ir violetinę spalvą; violetinė niekur kitur; raudona tik klaidoms ir
//   negrįžtamiems veiksmams (tikrinama apskaičiuota CSS spalva)
// test('TA-163 UI-18 UI-23: …')

// TA-164 · TS-23 · E · planuojamas
// Įvestis: Mygtukų stiliai
// Laukiama: Pagrindinis – užpildytas, antriniai – kontūriniai, negrįžtami – raudoni
// test('TA-164 UI-22: …')

// TA-166 · TS-23 · E · planuojamas
// Įvestis: Iššokantis pranešimas
// Laukiama: Apačioje per vidurį; klaidos – raudoname fone su šauktuku, informacinis – pilkame;
//   išnyksta po 5 s arba paspaudus „×“
// test('TA-166 UI-33: …')

export {}
