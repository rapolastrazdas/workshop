"""Vektorizavimo komponentas «DI» (NI-25): kortų būsenos ir paieškos užklausos paverčiamos vektoriais.

Suderintas modelis parsisiunčiamas iš „GitHub Releases“ pagal žymą MODEL_VERSION (NFR-46) ir
laikomas bendrame tome MODEL_DIR/<versija>. Vektoriai skaičiuojami „sentence-transformers“
biblioteka procesoriumi (NFR-24, NFR-44). Kol MODEL_VERSION nenustatytas, sistema veikia be
vektorių: kortų būsenos neskaičiuojamos, semantinė paieška nepasiekiama.
"""

import hashlib
import json
import logging
import os
import shutil
import tarfile
import tempfile
import uuid
from collections.abc import Callable, Sequence
from functools import lru_cache
from pathlib import Path

import httpx

from ..data import vector
from .state_split import REQUIRES, CardState, split_card

LOG = logging.getLogger(__name__)
DEFAULT_REPO = "rapolastrazdas/workshop"
RELEASE_URL = "https://github.com/{repo}/releases/download/{version}/model.tar.gz"
# Būsenos įrašo ID – pastovus pagal kortą ir būsenos raktą (FR-33), todėl atnaujinant perrašomas.
STATE_NAMESPACE = uuid.UUID("6f1c2a52-6a1e-4c1e-9d55-0b6c25a1f3a4")


class ModelUnavailable(Exception):
    """Modelio nepavyko parsisiųsti arba jis neatitinka nurodytos versijos."""


# --- Modelio parsisiuntimas (NFR-46, NFR-54) ---

def model_version() -> str:
    return os.getenv("MODEL_VERSION", "").strip()


def models_dir() -> Path:
    return Path(os.getenv("MODEL_DIR", "/models"))


def release_url(version: str) -> str:
    return RELEASE_URL.format(repo=os.getenv("MODEL_REPO") or DEFAULT_REPO, version=version)


def _lock(file) -> None:
    """Išskirtinis užraktas (Linux konteineriuose). Windows, kur fcntl nėra, – be užrakto (tik vietiniai testai)."""
    try:
        import fcntl
    except ImportError:
        return
    fcntl.flock(file, fcntl.LOCK_EX)


def _stored_version(path: Path) -> str | None:
    file = path / "VERSION"
    return file.read_text(encoding="utf-8").strip() if file.exists() else None


def ensure_model(version: str, directory: Path | None = None, client: httpx.Client | None = None) -> Path:
    """Modelio aplankas MODEL_DIR/<versija>; jei jo nėra – parsisiunčiamas iš „GitHub Releases“."""
    directory = directory or models_dir()
    target = directory / version
    if _stored_version(target) == version:
        return target
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / ".lock", "a") as lock:
        # backend ir card-updater naudoja tą patį tomą: parsisiunčia tik vienas.
        _lock(lock)
        if _stored_version(target) == version:
            return target
        url = release_url(version)
        LOG.info("Parsisiunčiamas modelis %s iš %s", version, url)
        with tempfile.TemporaryDirectory(dir=directory, prefix=".download-") as tmp:
            archive = Path(tmp) / "model.tar.gz"
            own_client = client is None
            client = client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30, read=300))
            try:
                with client.stream("GET", url) as response:
                    if response.status_code != 200:
                        raise ModelUnavailable(f"{url}: HTTP {response.status_code}")
                    with archive.open("wb") as file:
                        for chunk in response.iter_bytes():
                            file.write(chunk)
            except httpx.HTTPError as error:
                raise ModelUnavailable(f"{url}: {error}") from error
            finally:
                if own_client:
                    client.close()
            try:
                with tarfile.open(archive) as tar:
                    tar.extractall(tmp, filter="data")   # be kelių už aplanko ribų ir nuorodų
            except (tarfile.TarError, OSError) as error:
                raise ModelUnavailable(f"{url}: sugadintas archyvas ({error})") from error
            extracted = Path(tmp) / "model"
            found = _stored_version(extracted)
            if found != version:
                raise ModelUnavailable(f"Archyvo versija {found!r} neatitinka žymos {version!r}")
            if target.exists():
                shutil.rmtree(target)
            extracted.rename(target)
    return target


# --- Koduotuvas ---

def default_loader(path: Path):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(str(path), device="cpu")


class StateEncoder:
    """Suderintas modelis: būsenų ir užklausų vektoriai, slenkstis (NFR-30) ir versija (NFR-54)."""

    def __init__(self, path: Path, version: str, loader: Callable = default_loader):
        self.path, self.version, self._loader, self._model = path, version, loader, None
        metrics = json.loads((path / "metrics.json").read_text(encoding="utf-8"))
        self.threshold = float(metrics["tuned"]["threshold"]["threshold"])

    @property
    def model(self):
        if self._model is None:
            LOG.info("Įkeliamas modelis %s", self.version)
            self._model = self._loader(self.path)
        return self._model

    @property
    def dimension(self) -> int:
        return int(self.model.get_sentence_embedding_dimension())

    @property
    def vector_config(self) -> dict:
        return {"size": self.dimension, "distance": "Cosine"}

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self.model.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True,
                                    batch_size=64, show_progress_bar=False)
        return [[float(x) for x in row] for row in vectors]

    def encode_query(self, text: str) -> list[float]:
        """Realiuoju laiku vektorizuojama tik užklausa (NI-25.6, NFR-39)."""
        return self.encode([text])[0]


@lru_cache(maxsize=1)
def _cached_encoder(version: str) -> StateEncoder:
    return StateEncoder(ensure_model(version), version)


def get_encoder(version: str | None = None) -> StateEncoder | None:
    """Nurodytos versijos koduotuvas, pagal nutylėjimą naudojant MODEL_VERSION."""
    if version is None:
        version = model_version()
    return _cached_encoder(version) if version else None


# --- Kortų būsenų įrašai (FR-34, NI-25.5) ---

def state_id(card_id: str, state: CardState) -> str:
    return str(uuid.uuid5(STATE_NAMESPACE, f"{card_id}:{state.key}"))


FINGERPRINT_KEYS = ("card_id", "key", "kind", "text", "ability_text", "face", "colors", "mana_only",
                    "rule_self_satisfied")


def fingerprint(record: dict) -> str:
    """Įrašo turinio santrauka: nepakitusios būsenos neperskaičiuojamos."""
    return hashlib.sha1(json.dumps([record[k] for k in FINGERPRINT_KEYS]).encode()).hexdigest()


def state_records(card_id: str, payload: dict) -> list[dict]:
    """Kortos būsenos (FR-33) kaip „Qdrant“ įrašų naudingoji informacija, be vektorių."""
    card = {**payload, "card_faces": payload.get("card_faces") or []}
    records = []
    for state in split_card(card):
        record = {
            "id": state_id(card_id, state),
            "card_id": card_id,
            "key": state.key,
            "kind": state.kind,
            "text": state.text,
            "ability_text": state.ability_text,
            "face": state.face,
            "colors": list(payload.get("colors") or []),
            "mana_only": state.mana_only,
            "rule_self_satisfied": state.self_satisfied,
        }
        record["fingerprint"] = fingerprint(record)
        records.append(record)
    return records


def mark_self_sufficiency(records: list[dict], vectors: list[list[float]], threshold: float) -> None:
    """FR-34: reikalaujama būsena patenkinama pačios kortos, jei ją atitinka taisyklė (FR-33) arba
    kurios nors tos pačios kortos kuriamos būsenos panašumas viršija slenkstį (NFR-30). Korta
    savarankiška, jei patenkina visas savo reikalaujamas būsenas, išskyrus vien manos."""
    creates = [vectors[i] for i, r in enumerate(records) if r["kind"] != REQUIRES]
    sufficient = True
    for record, vector in zip(records, vectors, strict=True):
        if record["kind"] != REQUIRES:
            record["self_satisfied"] = False
            continue
        best = max((sum(a * b for a, b in zip(vector, other, strict=True)) for other in creates),
                   default=-1.0)
        record["self_satisfied"] = bool(record["rule_self_satisfied"] or best >= threshold)
        if not record["mana_only"] and not record["self_satisfied"]:
            sufficient = False
    for record in records:
        record["card_self_sufficient"] = sufficient


# --- Paieška pagal būsenas (NI-25.6; naudos semantinė ir panašių kortų paieška) ---

def nearest_states(text: str, limit: int, kind: str | None = None, encoder: StateEncoder | None = None,
                   client: httpx.Client | None = None) -> list[dict]:
    """Artimiausios užklausai būsenos: vektorizuojama tik užklausa, būsenų vektoriai jau
    apskaičiuoti „Qdrant“ duomenų bazėje (NI-25.6, NFR-39)."""
    encoder = encoder or get_encoder()
    if encoder is None:
        raise ModelUnavailable("MODEL_VERSION nenustatytas")
    query = encoder.encode_query(text)
    must = [{"key": "kind", "match": {"value": kind}}] if kind else None
    if client is not None:
        return vector.search(client, vector.states_collection(), query, limit, must)
    with vector.connect() as own:
        return vector.search(own, vector.states_collection(), query, limit, must)
