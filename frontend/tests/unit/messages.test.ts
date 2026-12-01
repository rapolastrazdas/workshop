// Playwright be naršyklės (projektas unit): TS-23 Bendrieji sąsajos reikalavimai.
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })

// TA-165 · TS-23 · V · planuojamas
// Įvestis: Visi `messages.ts` tekstai
// Laukiama: Sutampa su 28 lentele (`msg.yml`), baigiasi tašku, be HTTP kodų, kintamos dalys `{…}`,
//   skaičius po dvitaškio, pavadinimai „…“ kabutėse
// test('TA-165 UI-28 UI-29 UI-30 UI-35 MSG-01 MSG-02 MSG-03 MSG-04 MSG-05 MSG-06 MSG-07 MSG-08 MSG-09 MSG-10 MSG-11 MSG-12 MSG-13 MSG-14 MSG-15 MSG-16 MSG-17 MSG-18 MSG-19 MSG-20 MSG-21 MSG-22 MSG-23 MSG-24 MSG-25 MSG-26 MSG-27 MSG-28 MSG-29 MSG-30 MSG-31 MSG-32 MSG-33 MSG-34 MSG-35 MSG-36 MSG-37 MSG-38 MSG-39 MSG-40 MSG-41: …')

export {}
