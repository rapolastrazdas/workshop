// Playwright: TS-13 Kaladės kortų sąrašo redagavimas.
// test.describe('TS-13 Kaladės kortų sąrašo redagavimas', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-083 · TS-13 · I + E · planuojamas
// Įvestis: Kaladė su kortomis, kurių manos vertė 0–7, žemėmis ir svarstomomis
// Laukiama: Grupės 0, 1, 2, 3, 4, 5, 6+ ir „Žemės“ su kortų skaičiumi; svarstomos atskirai ir
//   neįskaičiuotos į kortų skaičių
// test('TA-083 FR-12 NFR-29 UI-01: …')

// TA-084 · TS-13 · I + E · planuojamas
// Įvestis: Kito naudotojo kaladės ir neegzistuojančios kaladės ID
// Laukiama: Abiem atvejais tas pats atsakymas ir MSG-13
// test('TA-084 FR-12 NFR-79 MSG-13: …')

// TA-085 · TS-13 · E · planuojamas
// Įvestis: Tuščia kaladė
// Laukiama: MSG-19
// test('TA-085 FR-12 MSG-19: …')

// TA-090 · TS-13 · E · planuojamas
// Įvestis: Pakeitimas ir puslapio perkrovimas
// Laukiama: Išsaugojimo mygtuko nėra; po perkrovimo pakeitimas išlikęs
// test('TA-090 FR-16: …')

// TA-091 · TS-13 · E · planuojamas
// Įvestis: Serveris grąžina 500 (Playwright `route`)
// Laukiama: Pakeitimas atšaukiamas sąsajoje, rodomas MSG-21
// test('TA-091 FR-16 NFR-39 MSG-21: …')

// TA-093 · TS-13 · I + E · neįgyvendinta
// Įvestis: Kaladė su žinomu sinergijų grafu
// Laukiama: Eilutėse ryšių skaičiai sveikaisiais skaičiais su ↙ ir ↗; manos ir savęs ryšiai
//   neįskaičiuoti; atsietai kortai 0 ir 0
// test('TA-093 FR-12 FR-29 NFR-27: …')

// TA-094 · TS-13 · E · planuojamas
// Įvestis: Manos kainos ir spalvos
// Laukiama: Vaizduojamos „Scryfall“ manos simbolių paveikslėliais
// test('TA-094 NFR-28 UI-02 UI-17: …')

// TA-095 · TS-13 · E · planuojamas
// Įvestis: Paieškos rezultatų ir redaktoriaus mygtukai
// Laukiama: Visur „+ Pagrindinis“, „+ Svarstomos“, „+“, „−“
// test('TA-095 UI-20: …')

export {}
