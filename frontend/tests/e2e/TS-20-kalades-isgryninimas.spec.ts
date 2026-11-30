// Playwright: TS-20 Kaladės išgryninimas.
// test.describe('TS-20 Kaladės išgryninimas', () => { ... })
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-134 · TS-20 · I + E · neįgyvendinta
// Įvestis: Vienas potinklis; nė vieno; kaladė be pagrindinių
// Laukiama: MSG-31 ir potinklį galima pasirinkti; MSG-41; MSG-29
// test('TA-134 FR-28 MSG-29 MSG-31 MSG-41: …')

// TA-135 · TS-20 · E · neįgyvendinta
// Įvestis: Žymimieji langeliai; „Žymėti visas“; „Išimti“ ir „Perkelti į svarstomas“
// Laukiama: Iš pradžių nepažymėti; pašalinamos arba perkeliamos visos pažymėtų kortų kopijos viena
//   užklausa; pakeitimas išsaugotas
// test('TA-135 FR-28 FR-16 L-16: …')

export {}
