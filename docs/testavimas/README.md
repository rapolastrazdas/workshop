# Testavimas

- `reikalavimai.yml` – visi FR ir NFR bei NI-23–NI-25 priėmimo kriterijai su patikrinimo
  būdu (V, I, E, K, P, D, R) ir būsena. Šiuo metu paruošti NI-23, NI-24 ir NI-25.
- Testai žymimi atvejo ir reikalavimų ID (`tools/pytest_traceability.py`):

  ```python
  @pytest.mark.ta("TA-154")
  @pytest.mark.req("FR-33")
  def test_...
  ```

- CI (`backend.yml`) surenka JUnit ataskaitas ir `tools/atsekamumas.py` sudaro lentelę
  „reikalavimas → testai → rezultatas“. Ji rodoma paleidimo santraukoje ir išsaugoma artefakte
  `testu-ataskaitos`. Vartai nepraeina, jei įgyvendintas, automatiškai tikrinamas reikalavimas
  neturi praėjusio testo arba kuris nors jo testas nepraėjo.
- Vietoje:

  ```sh
  cd backend && pytest -q --junitxml=../reports/backend.xml
  cd ../ml && pytest -q --junitxml=../reports/ml.xml
  cd .. && python tools/atsekamumas.py --reikalavimai docs/testavimas/reikalavimai.yml --junit "reports/*.xml"
  ```

- Fiktūros: `backend/tests/fixtures/scryfall/oracle_cards_small.jsonl` (61 tikras „Scryfall“
  objektas, tarp jų žetonas, emblema, „Un“, „Alchemy“, dvipusės kortos) ir
  `backend/tests/fixtures/state_split/etalon.json` (FR-33 etalonas, 15 kortų).
- Rankiniai patikrinimai (R): NFR-26, NFR-60, NFR-67, NFR-89, NFR-90 ir peržiūros dalis
  NFR-41 – protokolai ataskaitos 3.10 skyriuje.
