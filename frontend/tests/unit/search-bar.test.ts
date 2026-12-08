// Playwright be naršyklės (projektas unit): TS-05 Paieška pagal pavadinimą ir „Scryfall“ sintaksę; TS-06 Semantinė paieška.
// Atvejai aprašyti docs/testavimas/scenarijai.yml. Testo pavadinimas prasideda atvejo ir jo
// reikalavimų ID – iš jų tools/atsekamumas.py susieja JUnit rezultatą su atveju, pvz.:
//   test('TA-021 MSG-10 UI-36: langas „Šalinti paskyrą?“', async ({ page }) => { ... })
import { expect, test } from '@playwright/test'
import { defaultSearchMode, fitQuery, isSearchMode, searchModes } from '../../src/cards'

// TA-029 · TS-05 · I + V · planuojamas
// Įvestis: 950 ir 951 simbolio užklausa; tuščias laukas
// Laukiama: 950 priimama; 951 – 422; tuščiam laukui paieškos mygtukas neaktyvus
// test('TA-029 FR-18 UI-06: …')

// TA-043 · TS-06 · I + V · planuojamas
// Įvestis: 200 ir 201 simbolio užklausa
// Laukiama: 200 priimama, 201 – atmetama
test('TA-043 FR-19 UI-06 NI-14.2: natūralios kalbos užklausa ribojama 200 simbolių', () => {
  expect(searchModes.natural.maxLength).toBe(200)
  expect(fitQuery('a'.repeat(200), 'natural')).toHaveLength(200)
  expect(fitQuery('a'.repeat(201), 'natural')).toHaveLength(200)
  expect(fitQuery('a'.repeat(201), 'syntax')).toHaveLength(201)
  expect([searchModes.syntax.maxLength, searchModes.similar.maxLength]).toEqual([950, 150])
})

test('UI-38: numatytasis paieškos režimas – „Natūrali kalba“', () => {
  expect(defaultSearchMode).toBe('natural')
  expect(isSearchMode('natural')).toBe(true)
  expect(isSearchMode('toString')).toBe(false)
  expect(searchModes.natural.placeholder).toBe('Aprašykite efektą angliškai, pvz., draw a card when a creature dies')
})
