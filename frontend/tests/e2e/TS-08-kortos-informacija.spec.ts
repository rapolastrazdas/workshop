// Playwright: TS-08 Kortos informacija.
// test.describe('TS-08 Kortos informacija', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-052 · TS-08 · E · planuojamas
// Įvestis: Dvipusė korta
// Laukiama: Rodomos abi pusės su paveikslėliais
// test('TA-052 FR-21: …')

// TA-053 · TS-08 · I + E · planuojamas
// Įvestis: Atidarytas langas
// Laukiama: `img src` – „Scryfall“ paveikslėlių serverio adresas; serveryje nėra paveikslėlių
//   galinio taško; paveikslėlis neapkarpytas (`object-fit` ne `cover`)
// test('TA-053 NFR-17 NFR-20 NFR-87 NI-23.6: …')

// TA-054 · TS-08 · E · planuojamas
// Įvestis: Langas atidarytas iš redaktoriaus
// Laukiama: Yra skaitikliai „Pagrindinės“ ir „Svarstomos“ su „+“ ir „−“ bei skiltys „Įgalina“ ir
//   „Įgalinama“
// test('TA-054 FR-21 L-11: …')

// TA-055 · TS-08 · E · planuojamas
// Įvestis: Langas uždaromas „×“ ir Esc
// Laukiama: Langas uždaromas
// test('TA-055 L-11 UI-14: …')

// TA-056 · TS-08 · E · planuojamas
// Įvestis: Svečias atidaro kortą
// Laukiama: Kaladės veiksmų nėra, „Rasti panašias“ yra
// test('TA-056 UI-08 NFR-65: …')

// TA-057 · TS-08 · E · planuojamas
// Įvestis: Paspaudžiamas kortos pavadinimas redaktoriuje ir paveikslėlis paieškos rezultatuose
// Laukiama: Abiem atvejais atsidaro L-11
// test('TA-057 UI-16: …')

export {}
