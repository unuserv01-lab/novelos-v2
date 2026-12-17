"""Unit tests for the Lebrel image adapter (offline: HTTP is stubbed).

The live endpoint is verified only up to the billing gate (HTTP 402
insufficient_quota on this account, 27 Nov 2026); these tests pin the
request shape, the retry rules and the error mapping without network.
"""

from __future__ import annotations

import base64
import io
import json
import sys
import types
import urllib.error
import urllib.request

import pytest
from PIL import Image

from novelos.config import load_settings
from novelos.libs.models import adapters
from novelos.libs.models.adapters import LebrelImage, PollinationsImage, ProviderError, make_image


# ------------------------------------------------------------------ fakes
def _webp_bytes(w=100, h=200) -> bytes:
    import random
    rng = random.Random(7)
    im = Image.new("RGB", (w, h))
    im.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256))
                for _ in range(w * h)])
    buf = io.BytesIO()
    im.save(buf, "WEBP")
    return buf.getvalue()


def _ok_payload() -> dict:
    return {"created": 1, "data": [{"b64_json": base64.b64encode(_webp_bytes()).decode(),
                                    "size": "1216x1792", "seed": 7}]}


class FakeResponse:
    def __init__(self, payload: dict, headers=None):
        self._body = json.dumps(payload).encode()
        self.headers = headers or {}
        self.status = 200

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    """Scripted outcomes: FakeResponse or urllib.error.HTTPError, in order."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def open(self, req, timeout=None):
        self.requests.append(req)
        if not self.outcomes:
            raise AssertionError("fake opener ran out of scripted outcomes")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _http_error(code: int, body: str, retry_after=None) -> urllib.error.HTTPError:
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else {}
    return urllib.error.HTTPError("https://attested.lebrel.ai/v1/images/generations",
                                  code, "error", headers, io.BytesIO(body.encode()))


@pytest.fixture
def lebrel_env(tmp_path, monkeypatch):
    """Stub the credential helper + urllib opener; return (adapter, opener, calls)."""
    calls = []
    stub = types.ModuleType("dynamic_credentials")

    def add_surrogate_to_request(request, credential_name, **kwargs):
        calls.append((credential_name, kwargs.get("allowed_hosts")))
        request.add_header("Authorization", "Bearer hsurr:test")

    stub.add_surrogate_to_request = add_surrogate_to_request
    monkeypatch.setitem(sys.modules, "dynamic_credentials", stub)
    sleeps = []
    monkeypatch.setattr("time.sleep", lambda s: sleeps.append(s))
    return calls, sleeps


def _make_adapter(tmp_path, monkeypatch, **env):
    settings = load_settings({"NOVELOS_HOME": str(tmp_path), **env})
    return LebrelImage(settings)


def _install_opener(monkeypatch, outcomes):
    opener = FakeOpener(outcomes)
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: opener)
    return opener


def _header(req, name):
    for k, v in list(req.headers.items()) + list(req.unredirected_hdrs.items()):
        if k.lower() == name.lower():
            return v
    return None


def _body(req):
    return json.loads(req.data.decode())


# ------------------------------------------------------------------ tests
def test_generate_returns_normalized_png(tmp_path, monkeypatch, lebrel_env):
    calls, _ = lebrel_env
    adapter = _make_adapter(tmp_path, monkeypatch)
    opener = _install_opener(monkeypatch, [FakeResponse(_ok_payload())])
    png = adapter.generate("a red circle", [], (720, 1280))
    im = Image.open(io.BytesIO(png))
    assert im.format == "PNG" and im.size == (720, 1280)
    assert len(opener.requests) == 1
    req = opener.requests[0]
    assert req.full_url == LebrelImage.ENDPOINT
    body = _body(req)
    assert body == {"model": "lebrel/chroma1-hd", "prompt": "a red circle",
                    "size": "720x1280", "quality": "hd", "n": 1,
                    "response_format": "b64_json"}
    assert _header(req, "Idempotency-Key")
    assert _header(req, "Authorization") == "Bearer hsurr:test"
    assert calls == [("custom.lebrel", ["attested.lebrel.ai"])]
    assert adapter.last_size == "1216x1792"


def test_generate_uses_configured_model_and_quality(tmp_path, monkeypatch, lebrel_env):
    adapter = _make_adapter(tmp_path, monkeypatch,
                            LEBREL_IMAGE_MODEL="lebrel/chroma1-hd",
                            LEBREL_IMAGE_QUALITY="standard")
    opener = _install_opener(monkeypatch, [FakeResponse(_ok_payload())])
    adapter.generate("x", [], (720, 1280))
    body = _body(opener.requests[0])
    assert body["model"] == "lebrel/chroma1-hd" and body["quality"] == "standard"


def test_prompt_over_limit_raises_without_http(tmp_path, monkeypatch, lebrel_env):
    adapter = _make_adapter(tmp_path, monkeypatch)
    opener = _install_opener(monkeypatch, [FakeResponse(_ok_payload())])
    with pytest.raises(ProviderError, match="4000"):
        adapter.generate("x" * 4001, [], (720, 1280))
    assert opener.requests == []


def test_402_insufficient_quota_is_terminal(tmp_path, monkeypatch, lebrel_env):
    adapter = _make_adapter(tmp_path, monkeypatch)
    err = _http_error(402, '{"error":{"code":"insufficient_quota",'
                           '"message":"Insufficient prepaid credit"}}')
    opener = _install_opener(monkeypatch, [err])
    with pytest.raises(ProviderError, match="no prepaid balance"):
        adapter.generate("x", [], (720, 1280))
    assert len(opener.requests) == 1  # never retried: it needs funds


def test_401_and_404_are_terminal(tmp_path, monkeypatch, lebrel_env):
    adapter = _make_adapter(tmp_path, monkeypatch)
    for code, pattern in ((401, "rejected the key"), (404, "not found")):
        opener = _install_opener(
            monkeypatch, [_http_error(code, '{"error":{"message":"nope"}}')])
        with pytest.raises(ProviderError, match=pattern):
            adapter.generate("x", [], (720, 1280))
        assert len(opener.requests) == 1


def test_429_retries_with_same_key(tmp_path, monkeypatch, lebrel_env):
    _, sleeps = lebrel_env
    adapter = _make_adapter(tmp_path, monkeypatch)
    opener = _install_opener(monkeypatch, [
        _http_error(429, '{"error":{"message":"slow down"}}', retry_after=2),
        FakeResponse(_ok_payload())])
    png = adapter.generate("x", [], (720, 1280))
    assert len(png) > 1000
    assert len(opener.requests) == 2
    keys = [_header(r, "Idempotency-Key") for r in opener.requests]
    assert keys[0] == keys[1]  # same key: charged once
    assert sleeps == [2.0]


def test_503_retries_then_succeeds(tmp_path, monkeypatch, lebrel_env):
    adapter = _make_adapter(tmp_path, monkeypatch)
    opener = _install_opener(monkeypatch, [
        _http_error(503, "bad gateway"), FakeResponse(_ok_payload())])
    assert len(adapter.generate("x", [], (720, 1280))) > 1000
    assert len(opener.requests) == 2


def test_409_uses_a_fresh_key(tmp_path, monkeypatch, lebrel_env):
    adapter = _make_adapter(tmp_path, monkeypatch)
    opener = _install_opener(monkeypatch, [
        _http_error(409, '{"error":{"code":"idempotency_key_used"}}'),
        FakeResponse(_ok_payload())])
    assert len(adapter.generate("x", [], (720, 1280))) > 1000
    keys = [_header(r, "Idempotency-Key") for r in opener.requests]
    assert keys[0] != keys[1]


def test_make_text_is_lebrel_only(tmp_path):
    """v3: Lebrel is the only text provider; anything else fails loudly."""
    from novelos.libs.models.adapters import LebrelText, make_text
    settings = load_settings({"NOVELOS_HOME": str(tmp_path)})
    assert settings.text_provider == "lebrel"
    assert isinstance(make_text(settings), LebrelText)
    for bad in ("gemini", "openrouter", "mock"):
        bad_settings = load_settings({"NOVELOS_HOME": str(tmp_path),
                                      "NOVELOS_TEXT_PROVIDER": bad})
        with pytest.raises(ProviderError, match="only supports 'lebrel'"):
            make_text(bad_settings)


def test_make_image_registers_lebrel(tmp_path):
    settings = load_settings({"NOVELOS_HOME": str(tmp_path),
                              "NOVELOS_IMAGE_PROVIDER": "lebrel"})
    image = make_image(settings)
    assert isinstance(image, LebrelImage)
    assert image.name == "lebrel/chroma1-hd"


def test_invalid_quality_rejected(tmp_path):
    settings = load_settings({"NOVELOS_HOME": str(tmp_path),
                              "LEBREL_IMAGE_QUALITY": "ultra"})
    with pytest.raises(ProviderError, match="LEBREL_IMAGE_QUALITY"):
        LebrelImage(settings)


# ------------------------------------------------------------------ Pollinations (ported from Novel.os, 14 Nov 2026)
def _poll_png(size=(100, 100)):
    import random
    rng = random.Random(7)
    im = Image.new("RGB", size)
    im.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256))
                for _ in range(size[0] * size[1])])
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def test_pollinations_generate_normalizes_and_uses_stable_seed(monkeypatch):
    """PollinationsImage: prompt -> GET, bytes normalized to the requested size, same seed on retry."""
    import urllib.parse
    s = load_settings({})
    img = _poll_png()
    urls = []
    monkeypatch.setattr(adapters, "_http_bytes", lambda url, timeout, headers=None: urls.append(url) or img)
    out = adapters.PollinationsImage(s).generate("A red circle.", [], (80, 120))
    assert Image.open(io.BytesIO(out)).size == (80, 120)
    assert urls[0].startswith("https://image.pollinations.ai/prompt/")
    assert "model=flux" in urls[0] and "nologo=true" in urls[0]
    adapters.PollinationsImage(s).generate("A red circle.\nREVISION — fix it", [], (80, 120))
    seed = lambda u: urllib.parse.parse_qs(urllib.parse.urlparse(u).query)["seed"][0]
    assert seed(urls[0]) == seed(urls[1])  # a revision retry regenerates from the same seed


def test_pollinations_rejects_unreadable_bytes(monkeypatch):
    monkeypatch.setattr(adapters, "_http_bytes", lambda url, timeout, headers=None: b"not an image")
    with pytest.raises(ProviderError):
        adapters.PollinationsImage(load_settings({})).generate("p", [], (80, 120))
