"""Modelio parsisiuntimas pagal „GitHub Releases“ žymą (NFR-46, NFR-54)."""

import io
import json
import tarfile

import httpx
import pytest

from app.domain import vectorizer

TAG = "model-20261205-1417-t1180"


def archive(version: str, extra: dict[str, bytes] | None = None) -> bytes:
    files = {"model/VERSION": f"{version}\n".encode(),
             "model/metrics.json": json.dumps({"tuned": {"threshold": {"threshold": 0.7}}}).encode(),
             "model/config.json": b"{}", **(extra or {})}
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def release(content: bytes, status: int = 200):
    requests = []

    def handler(request):
        requests.append(str(request.url))
        return httpx.Response(status, content=content)
    return httpx.Client(transport=httpx.MockTransport(handler)), requests


@pytest.mark.ta("TA-192")
@pytest.mark.req("NFR-46", "NFR-54")
def test_model_is_downloaded_once_by_release_tag(tmp_path, monkeypatch):
    monkeypatch.delenv("MODEL_REPO", raising=False)
    client, requests = release(archive(TAG))
    path = vectorizer.ensure_model(TAG, tmp_path, client)
    assert requests == [f"https://github.com/rapolastrazdas/workshop/releases/download/{TAG}/model.tar.gz"]
    assert path == tmp_path / TAG and (path / "VERSION").read_text().strip() == TAG
    assert vectorizer.StateEncoder(path, TAG, loader=lambda _: None).threshold == 0.7

    vectorizer.ensure_model(TAG, tmp_path, client)
    assert len(requests) == 1                                  # kitą kartą imama iš tomo


@pytest.mark.ta("TA-192")
@pytest.mark.req("NFR-46", "NFR-54")
@pytest.mark.parametrize("content,status", [
    (archive("model-kitas"), 200),                                   # versija neatitinka žymos
    (b"", 404),                                                      # tokio išleidimo nėra
    (archive(TAG, {"../escape.txt": b"x"}), 200),                    # kelias už aplanko ribų
    (b"not a tar", 200),                                             # sugadintas archyvas
])
def test_wrong_missing_or_unsafe_archives_are_rejected(tmp_path, content, status):
    client, _ = release(content, status)
    with pytest.raises(vectorizer.ModelUnavailable):
        vectorizer.ensure_model(TAG, tmp_path, client)
    assert not (tmp_path / TAG).exists() and not (tmp_path / "escape.txt").exists()


@pytest.mark.ta("TA-192")
@pytest.mark.req("NFR-46")
def test_repository_can_be_changed_for_forks(monkeypatch):
    monkeypatch.setenv("MODEL_REPO", "kitas/workshop")
    assert vectorizer.release_url(TAG).startswith("https://github.com/kitas/workshop/releases/download/")
