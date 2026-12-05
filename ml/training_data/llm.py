import json
import logging
import os
import time
import urllib.error
import urllib.request
from collections import Counter, deque
from collections.abc import Callable
from datetime import UTC, datetime

from . import config
from .jsonl import read_json, write_json

LOG = logging.getLogger(__name__)
USAGE_FILE = config.WORK_DIR / "llm_usage.json"

LINK_PROMPT = """You label Magic: The Gathering card synergies for training a text embedding model.
You get numbered pairs of cards that form combos. Each card is split into states: "Requires"
(a condition or cost) and "Creates" (an effect). For every pair, find each case where a Creates
state of one card satisfies a Requires state of the other card. Use only that pair's state ids.
Most pairs come with the combo from Commander Spellbook: what it produces, prerequisites and the
steps. Read the steps first: every step where card A's effect triggers, pays for, untaps, copies,
returns or otherwise enables card B (or the reverse) is a link between their matching states.
Steps may also name other cards: a combo of three or more cards can connect A and B only through
another card; then, and only then, use "links": [].
A link always connects card A with card B: never link two states of the same card (ids with the
same letter, e.g. P1A2 and P1A4).
These cards form combos, so most pairs have at least one link. Typical links: an untap effect
satisfies a cost with {{T}} (untap_tap); an "Add mana" effect satisfies a mana cost (mana); a cost
reduction satisfies a cost it makes cheaper (cost_reduction); creating tokens or copies satisfies
"enters" or "a creature enters" conditions (tokens, enters); sacrificing or a creature dying
satisfies "dies" or "sacrifice" conditions (sacrifice, dies_or_leaves); returning or milling cards
satisfies graveyard conditions (graveyard); putting counters satisfies counter conditions (counters).
A casting cost ("casting a ... spell with mana cost ...") is linked only when the combo casts that
card again (bounce, flicker, recursion) and the other card provides the mana for it, makes it cheaper
or lets it be cast for free; never just because the other card can produce mana.
For each link give:
- kind: one of {kinds}
- sentence: one short plain-English sentence a beginner would use to describe what the
  Requires state needs (no card names).
Answer with JSON only, one entry per pair: {{"pairs": [{{"n": <pair number>, "how": "<sentence>", "links":
[{{"requires": "<id>", "creates": "<id>", "kind": "<kind>", "sentence": "<text>"}}]}}]}}.
First write "how": one sentence on how card A and card B interact in the steps (or "only through
another card"). Then list the links that sentence describes: in every link one id is from card A
(P<n>A...) and the other from card B (P<n>B...).
Use "links": [] if no state of that pair satisfies another."""

CONFIRM_PROMPT = """You check negative examples for a Magic: The Gathering embedding model.
You get numbered tasks. Each has an anchor "Requires" state and candidate "Creates" states.
For every task, list the candidates that do NOT satisfy the anchor. Answer with JSON only,
one entry per task: {"tasks": [{"n": <task number>, "not_satisfying": ["<candidate id>", ...]}]}."""


STATS: Counter = Counter()  # praleisti ryšiai (žurnalui): same_card – abi būsenos iš tos pačios kortos


class QuotaExhausted(Exception):
    pass


class InvalidAnswer(ValueError):
    pass


class ProviderError(RuntimeError):
    """Teikėjas nepasiekiamas arba ilgai grąžina 429 – bandoma kitą kartą."""


class ProviderRejected(RuntimeError):
    """Teikėjas atmeta užklausą dėl konfigūracijos (HTTP 401, 403, 404): neteisingas raktas, nėra
    prieigos arba modelio. Kartoti neverta – darbas sustabdomas su aiškiu pranešimu."""


REJECTED_CODES = {401, 403, 404}
INVALID_REQUEST_CODES = {400, 413, 422}
HTTP_ATTEMPTS = 4
COOLDOWN_SECONDS = 60.0        # HTTP 429 be „retry-after“: teikėjas pailsi tiek, kiti dirba toliau
LONG_RETRY_AFTER = 600.0       # ilgesnis „retry-after“ – dienos limitas: teikėjas išjungiamas šiam paleidimui
USER_AGENT = "urzas-workshop-training-data/1.0"   # be jos „Cloudflare“ gali blokuoti „Python-urllib“


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


class ProviderPool:
    """LLM teikėjai su minutės ir dienos limitais (NFR-18). Neveikiantis teikėjas šiam paleidimui
    išjungiamas ir naudojamas kitas; kai neveikia nė vienas – ProviderError, kai limitai
    išnaudoti – QuotaExhausted. Kiekviena užklausa įrašoma į žurnalą."""

    MAX_FAILURES = 3          # tiek klaidų iš eilės (tinklas, 5xx) – teikėjas išjungiamas šiam paleidimui

    def __init__(self, providers=config.LLM_PROVIDERS, usage_file=None,
                 transport: Callable[[dict, dict], dict] | None = None,
                 clock=time.monotonic, sleep=time.sleep):
        # Papildomos paskyros (`extra`) naudojamos tik su raktu, net kai transportas pakeistas (testai).
        self.providers = [p for p in providers
                          if os.getenv(p.get("key_env", "")) or (transport and not p.get("extra"))]
        if not self.providers:
            raise RuntimeError("Nenurodytas nė vienas LLM raktas: "
                               + ", ".join(p.get("key_env", p["name"]) for p in providers))
        self.usage_file = usage_file or USAGE_FILE
        self.usage = read_json(self.usage_file, {})
        self.transport = transport or self._http
        self.clock, self.sleep = clock, sleep
        self.last_call: dict[str, float] = {}
        self.failures: dict[str, int] = {}
        self.disabled: dict[str, str] = {}
        self.cooldown: dict[str, float] = {}                    # po HTTP 429: iki kada teikėjas nenaudojamas
        self.recent: dict[str, deque] = {}                      # (laikas, žetonai) per paskutinę minutę
        self.requests = 0
        self.logged = 0
        for p in self.providers:
            LOG.info("LLM teikėjas %s: modelis %s, %s užkl./min, šiandien %s", p["name"], p["model"],
                     p["requests_per_minute"], self.describe_usage(p))
        missing = [p["name"] for p in providers if p not in self.providers and not p.get("extra")]
        if missing:
            LOG.info("LLM teikėjai be rakto (nenaudojami): %s", ", ".join(missing))

    def _day(self, name: str) -> dict:
        day = self.usage.setdefault(_today(), {})
        return day.setdefault(name, {"requests": 0, "tokens": 0})

    def describe_usage(self, provider: dict) -> str:
        used = self._day(provider["name"])
        return (f"{used['requests']}/{provider['requests_per_day'] or '∞'} užkl., "
                f"{used['tokens']}/{provider['tokens_per_day'] or '∞'} žet.")

    def share_used(self) -> float:
        """Kiek šiandienos bendro limito (žetonų ar užklausų, didesnė dalis) jau panaudota veikiančių teikėjų."""
        working = [p for p in self.providers if p["name"] not in self.disabled]
        shares = []
        for key in ("tokens", "requests"):
            limited = [p for p in working if p[f"{key}_per_day"]]
            if limited:
                total = sum(p[f"{key}_per_day"] for p in limited)
                shares.append(sum(min(self._day(p["name"])[key], p[f"{key}_per_day"]) for p in limited) / total)
        return max(shares, default=0.0)

    def _available(self, provider: dict, estimate: int) -> bool:
        if provider["name"] in self.disabled:
            return False
        used = self._day(provider["name"])
        if provider["requests_per_day"] and used["requests"] >= provider["requests_per_day"]:
            return False
        return not provider["tokens_per_day"] or used["tokens"] + estimate <= provider["tokens_per_day"]

    def _choose(self, estimate: int) -> dict:
        available = [p for p in self.providers if self._available(p, estimate)]
        if not available:
            if len(self.disabled) == len(self.providers):
                raise ProviderError("neveikia nė vienas teikėjas: " + "; ".join(
                    f"{name} – {reason}" for name, reason in self.disabled.items()))
            LOG.info("Šiandienos LLM limitai išnaudoti: %s", "; ".join(
                f"{p['name']} {self.describe_usage(p)}" for p in self.providers))
            raise QuotaExhausted

        return min(available, key=lambda p: self._ready_at(p, estimate))

    def _minute_window(self, name: str) -> deque:
        window = self.recent.setdefault(name, deque())
        while window and window[0][0] <= self.clock() - 60:
            window.popleft()
        return window

    def _ready_at(self, provider: dict, estimate: int) -> float:
        """Kada teikėjui galima siųsti užklausą: užklausų per minutę riba, atvėsimas po HTTP 429
        ir žetonų per minutę riba (laukiama, kol iš minutės lango išeis pakankamai žetonų)."""
        name = provider["name"]
        ready = max(self.last_call.get(name, float("-inf")) + 60 / provider["requests_per_minute"],
                    self.cooldown.get(name, float("-inf")))
        if limit := provider.get("tokens_per_minute"):
            window = self._minute_window(name)
            # tikėtinas dydis – ne mažesnis už paskutinių užklausų vidurkį (atsakymai būna ilgesni už įvertį)
            expected = max(estimate, sum(n for _, n in window) // len(window)) if window else estimate
            excess = sum(n for _, n in window) + expected - limit
            for sent_at, tokens in window:
                if excess <= 0:
                    break
                ready = max(ready, sent_at + 60)
                excess -= tokens
        return ready

    def _fail(self, provider: dict, reason: str, disable: bool = False) -> None:
        name = provider["name"]
        self.failures[name] = self.failures.get(name, 0) + 1
        LOG.warning("LLM %s klaida (%d iš eilės): %s", name, self.failures[name], reason)
        if disable or self.failures[name] >= self.MAX_FAILURES:
            self.disabled[name] = reason
            LOG.warning("LLM %s išjungiamas iki šio paleidimo pabaigos", name)

    def _rate_limited(self, provider: dict, retry_after: float | None, detail: str) -> None:
        """HTTP 429: trumpas „retry-after“ – teikėjas pailsi, o užklausa iškart siunčiama kitam;
        ilgas (dienos limitas) arba MAX_FAILURES kartų iš eilės – išjungiamas šiam paleidimui."""
        name = provider["name"]
        if retry_after is not None and retry_after > LONG_RETRY_AFTER:
            self._fail(provider, f"HTTP 429, retry-after {retry_after:.0f} s (dienos limitas) {detail}", disable=True)
            return
        pause = retry_after if retry_after is not None else COOLDOWN_SECONDS
        self.cooldown[name] = self.clock() + pause
        self._fail(provider, f"HTTP 429, pailsės {pause:.0f} s {detail}")

    def chat(self, system: str, user: str, estimate: int = 1000) -> str:
        body = {
            "temperature": 0, "reasoning_effort": config.LLM_REASONING,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        while True:
            provider = self._choose(estimate)
            wait = self._ready_at(provider, estimate)
            if (delay := wait - self.clock()) > 0:
                self.sleep(delay)
            self.last_call[provider["name"]] = self.clock()
            started = time.monotonic()
            try:
                response = self.transport(provider, {**body, "model": provider["model"]})
            except urllib.error.HTTPError as error:
                detail = _error_detail(error)
                where = f"{provider['name']} ({provider.get('key_env', '')}, modelis {provider['model']})"
                if error.code in REJECTED_CODES:
                    raise ProviderRejected(f"{where}: HTTP {error.code} {error.reason}. {detail}".strip()) from error
                if error.code in INVALID_REQUEST_CODES:
                    # Pvz., „Groq“ json_validate_failed: modelio atsakymas – ne JSON. Kartojama kaip netinkamas atsakymas.
                    raise InvalidAnswer(f"{provider['name']} HTTP {error.code}: {detail}") from error
                if error.code == 429:
                    self._rate_limited(provider, _retry_after(error), detail)
                else:
                    self._fail(provider, f"HTTP {error.code} {detail}")
                continue
            except (OSError, ValueError) as error:  # tinklas, laiko limitas, neteisingas JSON
                self._fail(provider, f"{type(error).__name__}: {error}")
                continue
            self.failures[provider["name"]] = 0
            self.requests += 1
            tokens = int((response.get("usage") or {}).get("total_tokens") or estimate)
            self._minute_window(provider["name"]).append((self.last_call[provider["name"]], tokens))
            used = self._day(provider["name"])
            used["requests"] += 1
            used["tokens"] += tokens
            write_json(self.usage_file, self.usage)
            answer_tokens = (response.get("usage") or {}).get("completion_tokens")
            LOG.info("LLM %s: %.1f s, %d žet. (atsakymas %s); šiandien %s", provider["name"],
                     time.monotonic() - started, tokens, answer_tokens, self.describe_usage(provider))
            try:
                content = response["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as error:
                raise InvalidAnswer(f"netikėtas atsakymo formatas: {error}") from error
            if self.logged < config.LLM_LOG_ANSWERS:
                self.logged += 1
                LOG.info("LLM užklausa %d:\n%s\nLLM atsakymas %d:\n%s", self.logged, user, self.logged, content)
            if not content:
                raise InvalidAnswer("tuščias atsakymas")
            return content

    @staticmethod
    def _http(provider: dict, body: dict) -> dict:
        request = urllib.request.Request(
            provider["url"], data=json.dumps(body).encode(), method="POST",
            headers={"Authorization": f"Bearer {os.environ[provider['key_env']].strip()}",
                     "Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        for attempt in range(1, HTTP_ATTEMPTS + 1):
            try:
                with urllib.request.urlopen(request, timeout=180) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                # 5xx – laikina teikėjo klaida, kartojama čia. 429 ir kitos – iš karto: 429 atveju
                # ProviderPool teikėją „atvėsina“ ir užklausą siunčia kitam, o ne laukia vietoje.
                if error.code < 500 or attempt == HTTP_ATTEMPTS:
                    raise
                delay = min(120.0, _retry_after(error) or 20 * attempt)
                LOG.warning("LLM %s: HTTP %d, laukiama %.0f s (bandymas %d iš %d)",
                            provider["name"], error.code, delay, attempt, HTTP_ATTEMPTS)
                time.sleep(delay)
        raise RuntimeError("unreachable")


def _retry_after(error: urllib.error.HTTPError) -> float | None:
    try:
        value = (error.headers or {}).get("retry-after")
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _error_detail(error: urllib.error.HTTPError) -> str:
    try:
        return (error.read() or b"").decode("utf-8", "replace").replace("\n", " ")[:300]
    except (OSError, ValueError):
        return ""


def _parse(answer: str) -> dict:
    try:
        data = json.loads(answer)
    except json.JSONDecodeError as error:
        raise InvalidAnswer(f"ne JSON: {error}") from error
    if not isinstance(data, dict):
        raise InvalidAnswer("atsakymas ne objektas")
    return data


def validate_links(entry: dict, card_a: dict, card_b: dict, aliases: dict[str, str]) -> list[dict]:
    states = {s["id"]: (card["id"], s) for card in (card_a, card_b) for s in card["states"]}
    links = entry.get("links")
    if not isinstance(links, list):
        raise InvalidAnswer("nėra sąrašo „links“")
    result, seen = [], set()
    for link in links:
        if not isinstance(link, dict):
            raise InvalidAnswer("ryšys ne objektas")
        req_id, cre_id = aliases.get(link.get("requires")), aliases.get(link.get("creates"))
        if req_id not in states or cre_id not in states:
            raise InvalidAnswer("nežinomas būsenos ID")
        req, cre = states[req_id], states[cre_id]
        if req[1]["kind"] != "requires" or cre[1]["kind"] != "creates":
            raise InvalidAnswer("sumaišytos būsenų rūšys")
        if req[0] == cre[0]:
            # Kortos sinergija pačiai sau – ne kombinacijos ryšys; ją vertina serveris (FR-34).
            STATS["same_card"] += 1
            continue
        if link.get("kind") not in config.INTERACTION_KINDS:
            raise InvalidAnswer(f"nežinoma sąveikos rūšis {link.get('kind')!r}")
        sentence = str(link.get("sentence") or "").strip()
        if not 3 <= len(sentence.split()) <= 30 or not sentence.isascii():
            raise InvalidAnswer("netinkamas pradedančiojo sakinys")
        if (req_id, cre_id) not in seen:
            seen.add((req_id, cre_id))
            result.append({"requires": req_id, "creates": cre_id, "kind": link["kind"],
                           "sentence": sentence})
    return result


def validate_confirmation(entry: dict, aliases: dict[str, str]) -> list[str]:
    ids = entry.get("not_satisfying")
    if not isinstance(ids, list) or any(i not in aliases for i in ids):
        raise InvalidAnswer("netinkami kandidatų ID")
    return [state_id for alias, state_id in aliases.items() if alias in ids]


def ask_batch(pool: ProviderPool, system: str, items: list, build: Callable, validate: Callable,
              list_key: str, tokens_per_item: int = 600) -> tuple[dict[int, object], dict[int, str]]:
    results: dict[int, object] = {}
    errors: dict[int, str] = {}
    pending = list(range(len(items)))
    for _ in range(config.LLM_RETRIES + 1):
        if not pending:
            break
        text, contexts = build([items[i] for i in pending])
        try:
            answer = pool.chat(system, text, estimate=tokens_per_item * len(pending))
            entries = _parse(answer).get(list_key)
            if not isinstance(entries, list):
                raise InvalidAnswer(f"nėra sąrašo „{list_key}“")
        except InvalidAnswer as invalid:
            LOG.warning("Netinkamas LLM atsakymas (visas paketas, %d elem.): %s", len(pending), invalid)
            errors.update(dict.fromkeys(pending, str(invalid)))
            continue
        by_number = {entry.get("n"): entry for entry in entries if isinstance(entry, dict)}
        still = []
        for number, (index, context) in enumerate(zip(pending, contexts, strict=True), 1):
            try:
                if number not in by_number:
                    raise InvalidAnswer(f"nėra atsakymo {number}")
                results[index] = validate(by_number[number], context)
            except InvalidAnswer as invalid:
                LOG.warning("Netinkamas LLM atsakymas (%d): %s", number, invalid)
                errors[index] = str(invalid)
                still.append(index)
        pending = still
    return results, {index: errors[index] for index in pending}


def link_batch(pairs: list[tuple]) -> tuple[str, list[tuple[dict, dict, dict[str, str]]]]:
    """Poros (korta A, korta B[, kombinacijos aprašymas]) kaip LLM užklausos tekstas ir slapyvardžiai."""
    blocks, contexts = [], []
    for n, (card_a, card_b, *rest) in enumerate(pairs, 1):
        note = rest[0] if rest else None
        aliases: dict[str, str] = {}
        lines = [f"Pair {n}", f"Card A: {card_a.get('name', '?')}", f"Card B: {card_b.get('name', '?')}"]
        if note:
            if note.get("produces"):
                lines.append("Combo: " + ", ".join(note["produces"]))
            if note.get("prerequisites"):
                lines.append("Prerequisites: " + note["prerequisites"])
            if note.get("steps"):
                lines.append("Steps: " + note["steps"])
        for letter, card in (("A", card_a), ("B", card_b)):
            for number, state in enumerate(card["states"], 1):
                alias = f"P{n}{letter}{number}"
                aliases[alias] = state["id"]
                lines.append(f"{alias} | {state['text']}")
        blocks.append("\n".join(lines))
        contexts.append((card_a, card_b, aliases))
    return "\n\n".join(blocks), contexts


def validate_link_entry(entry: dict, context: tuple[dict, dict, dict[str, str]]) -> list[dict]:
    return validate_links(entry, *context)


def confirm_batch(tasks: list[tuple[dict, list[dict]]]) -> tuple[str, list[dict[str, str]]]:
    blocks, contexts = [], []
    for n, (anchor, candidates) in enumerate(tasks, 1):
        aliases = {f"T{n}c{i}": c["id"] for i, c in enumerate(candidates, 1)}
        lines = [f"Task {n}", f"Anchor: {anchor['text']}"]
        lines += [f"{alias} | {c['text']}" for alias, c in zip(aliases, candidates, strict=True)]
        blocks.append("\n".join(lines))
        contexts.append(aliases)
    return "\n\n".join(blocks), contexts


def link_prompt() -> str:
    return LINK_PROMPT.format(kinds=", ".join(config.INTERACTION_KINDS))
