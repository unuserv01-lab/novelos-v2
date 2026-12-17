"""Pluggable model adapters. Swap provider with NOVELOS_TEXT_PROVIDER / NOVELOS_IMAGE_PROVIDER.

v3 (30 Nov 2026): the ONLY text provider is `lebrel`. The old deterministic
offline providers were deleted from production; the test suite uses its own
fakes in `tests/fakes.py` (never imported by production code).
`gemini` and `openrouter` text adapters were verified live 2026-11-14 (JSON mode; Gemini
sometimes 503 under load — retry). The Gemini image adapter is NOT usable on the free tier
(daily limit 0, 429, billing required). Run `novelos selftest-live` to re-check.
`pollinations` (image.pollinations.ai) is free with no API key — verified live 27 Nov 2026
(HTTP 200, real JPEG in ~6 s). `lebrel` (attested.lebrel.ai) is paid, $0.009/image:
the endpoint + auth path are verified live 27 Nov 2026 up to the billing gate
(HTTP 402 insufficient_quota — this account has no prepaid balance that pays
for images; free daily requests and trial credit never cover images).
`lebrel` text (chat completions, default lebrel/deepseek-v4.1-flash-uncensored)
is VERIFIED live 29 Nov 2026 (tiny JSON call returned {"ok": true}); unlike
images, text is covered by the trial credit and the free daily window
(22:00-02:00 WIB).
`edge-tts` (Microsoft Edge TTS) is 100% free with no API key; it has NOT been verified live either
(it needs network access to Microsoft's endpoint).
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from PIL import Image, ImageFont

from novelos.config import Settings


class ProviderError(RuntimeError):
    pass


FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def load_font(size: int):
    for p in FONT_PATHS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def normalize_image(data: bytes, size: tuple[int, int]) -> bytes:
    """Any provider image -> RGB PNG of exactly `size` (cover + centre crop)."""
    im = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = size
    scale = max(w / im.width, h / im.height)
    im = im.resize((max(w, round(im.width * scale)), max(h, round(im.height * scale))), Image.LANCZOS)
    left, top = (im.width - w) // 2, (im.height - h) // 2
    out = io.BytesIO()
    im.crop((left, top, left + w, top + h)).save(out, "PNG")
    return out.getvalue()


def _h(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest(), 16)


# ---------------------------------------------------------------- real providers (not live-verified)


def _http_json(url: str, body: dict, headers: dict, timeout: float, secret: str) -> dict:
    data = json.dumps(body).encode()
    last = ""
    for attempt in range(3):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}"
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError) as e:
            last = f"network error: {e}"
        time.sleep(2**attempt)
    raise ProviderError(last.replace(secret, "***") if secret else last)


def _http_bytes(url: str, timeout: float, headers: dict | None = None) -> bytes:
    """GET raw bytes (image providers). Retries on 429/5xx like _http_json."""
    last = ""
    for attempt in range(3):
        req = urllib.request.Request(url, method="GET", headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}"
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError) as e:
            last = f"network error: {e}"
        time.sleep(2**attempt)
    raise ProviderError(last)


def _key(name: str) -> str:
    v = os.environ.get(name, "")
    if not v:
        raise ProviderError(f"{name} is not set (put it in your shell or .env; never in the repo)")
    return v


def _loads(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except ValueError as e:
        raise ProviderError(f"model did not return valid JSON: {e}") from None


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


class GeminiText:
    def __init__(self, s: Settings):
        self.s, self.name = s, s.gemini_text_model

    def complete_json(self, task, system, user, payload):
        key = _key("GEMINI_API_KEY")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.s.gemini_text_model}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        r = _http_json(url, body, {"x-goog-api-key": key}, self.s.http_timeout, key)
        try:
            return _loads(r["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError):
            raise ProviderError(f"unexpected Gemini response shape: {str(r)[:200]}") from None


class GeminiImage:
    can_render = True
    def __init__(self, s: Settings):
        self.s, self.name = s, s.gemini_image_model

    def generate(self, prompt, references, size):
        key = _key("GEMINI_API_KEY")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.s.gemini_image_model}:generateContent"
        parts = [{"text": prompt}] + [{"inline_data": {"mime_type": "image/png", "data": _b64(b)}} for b in references]
        body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}}
        r = _http_json(url, body, {"x-goog-api-key": key}, self.s.http_timeout, key)
        for cand in r.get("candidates", []):
            for part in cand.get("content", {}).get("parts", []):
                blob = part.get("inlineData") or part.get("inline_data")
                if blob:
                    return normalize_image(base64.b64decode(blob["data"]), size)
        raise ProviderError(f"Gemini returned no image: {str(r)[:200]}")

    def review(self, image, checklist):
        key = _key("GEMINI_API_KEY")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.s.gemini_text_model}:generateContent"
        parts = [{"text": checklist}, {"inline_data": {"mime_type": "image/png", "data": _b64(image)}}]
        body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"responseMimeType": "application/json"}}
        r = _http_json(url, body, {"x-goog-api-key": key}, self.s.http_timeout, key)
        try:
            return _loads(r["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError):
            raise ProviderError("unexpected Gemini review response") from None


class OpenRouterText:
    def __init__(self, s: Settings):
        self.s, self.name = s, s.openrouter_text_model

    def complete_json(self, task, system, user, payload):
        key = _key("OPENROUTER_API_KEY")
        body = {
            "model": self.s.openrouter_text_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
        }
        r = _http_json("https://openrouter.ai/api/v1/chat/completions", body, {"Authorization": f"Bearer {key}"}, self.s.http_timeout, key)
        try:
            return _loads(r["choices"][0]["message"]["content"])
        except (KeyError, IndexError):
            raise ProviderError(f"unexpected OpenRouter response shape: {str(r)[:200]}") from None


class OpenRouterImage:
    can_render = True
    def __init__(self, s: Settings):
        self.s, self.name = s, s.openrouter_image_model

    def _chat(self, model, content, extra=None):
        key = _key("OPENROUTER_API_KEY")
        body = {"model": model, "messages": [{"role": "user", "content": content}], **(extra or {})}
        return _http_json("https://openrouter.ai/api/v1/chat/completions", body, {"Authorization": f"Bearer {key}"}, self.s.http_timeout, key)

    @staticmethod
    def _img(b: bytes):
        return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + _b64(b)}}

    def generate(self, prompt, references, size):
        content = [{"type": "text", "text": prompt}] + [self._img(b) for b in references]
        r = self._chat(self.s.openrouter_image_model, content, {"modalities": ["image", "text"]})
        try:
            url = r["choices"][0]["message"]["images"][0]["image_url"]["url"]
            return normalize_image(base64.b64decode(url.split(",", 1)[1]), size)
        except (KeyError, IndexError):
            raise ProviderError(f"OpenRouter returned no image: {str(r)[:200]}") from None

    def review(self, image, checklist):
        r = self._chat(self.s.openrouter_text_model, [{"type": "text", "text": checklist}, self._img(image)], {"response_format": {"type": "json_object"}})
        try:
            return _loads(r["choices"][0]["message"]["content"])
        except (KeyError, IndexError):
            raise ProviderError("unexpected OpenRouter review response") from None


def _ffprobe_duration(path: Path) -> float | None:
    """Duration in seconds via ffprobe (already installed on the VM). None if unreadable."""
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, timeout=30)
        return float(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
    except (subprocess.SubprocessError, ValueError, OSError):
        return None


class TTSAdapter:
    """Microsoft Edge TTS (edge-tts): 100% free, no API key.

    NOT verified live (it needs network access to Microsoft's TTS endpoint).
    `voice_id` is an Edge voice name (e.g. "id-ID-ArdiNeural"); when a
    character has no voice_id, the configured default voice is used.
    """
    name = "edge-tts"
    DEFAULT_VOICE = "id-ID-ArdiNeural"

    def __init__(self, s: Settings):
        self.s = s

    def synthesize(self, text: str, voice_id: str | None = None) -> tuple[bytes, float]:
        try:
            import asyncio
            import edge_tts
        except ImportError as e:
            raise ProviderError("edge-tts is not installed (pip install edge-tts)") from e
        voice = voice_id or self.s.tts_voice or self.DEFAULT_VOICE
        with tempfile.TemporaryDirectory(prefix="novelos_tts_") as tmp:
            out = Path(tmp) / "speech.mp3"
            try:
                asyncio.run(edge_tts.Communicate(text, voice).save(str(out)))
            except Exception as e:
                raise ProviderError(f"edge-tts failed for voice {voice!r}: {e}") from None
            if not out.exists() or out.stat().st_size == 0:
                raise ProviderError("edge-tts returned no audio")
            duration = _ffprobe_duration(out)
            if duration is None:
                duration = max(1.0, round(len(text) / 13.0, 2))  # fallback estimate
            return out.read_bytes(), duration


class PollinationsImage:
    """Free image generation, no key: https://image.pollinations.ai (model flux by default).

    Live-verified 2026-11-14: one 800x1280 panel prompt returned a usable JPEG in ~7s.
    Re-verified 27 Nov 2026 (HTTP 200, real JPEG, ~6 s for 256x256).
    Honest limits: the prompt travels as a URL query, so very long prompts can hit URL
    length limits; reference images are NOT sent (Pollinations takes image URLs, and this
    project has no public host for its reference bytes), so character consistency rests on
    the text description blocks in the prompt; a "pollinations.ai" watermark appeared even
    with nologo=true. The seed is derived from the prompt (before any REVISION note) so a
    retry regenerates from the same seed.
    """

    can_render = True

    def __init__(self, s: Settings):
        self.s, self.name = s, f"pollinations-{s.pollinations_model}"

    def generate(self, prompt, references, size):
        import urllib.parse

        seed = _h(prompt.split("REVISION")[0].strip()) % (2**31)
        q = urllib.parse.urlencode({
            "model": self.s.pollinations_model,
            "width": size[0],
            "height": size[1],
            "seed": seed,
            "nologo": "true",
        })
        url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) + "?" + q
        data = _http_bytes(url, self.s.http_timeout, {"User-Agent": "NovelOS/2.0"})
        if len(data) < 1000:
            raise ProviderError(
                f"pollinations returned a suspiciously small payload ({len(data)} bytes)")
        try:
            return normalize_image(data, size)
        except Exception as e:
            raise ProviderError(f"Pollinations returned unreadable image bytes: {e}") from None

    def review(self, image, checklist):
        return None  # no vision endpoint; only the automated checks run


class _Retry(RuntimeError):
    """Transient Lebrel failure: retry, optionally with a fresh idempotency key."""

    def __init__(self, message: str, wait: float, new_key: bool = False):
        super().__init__(message)
        self.wait = wait
        self.new_key = new_key


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ProviderError("lebrel refused a redirect; verify the endpoint")


def _retry_after(headers) -> float:
    try:
        return max(1.0, min(60.0, float(headers.get("Retry-After") or 0) or 5.0))
    except (TypeError, ValueError):
        return 5.0


class LebrelImage:
    """Lebrel image API (attested.lebrel.ai): OpenAI-shape images endpoint.

    POST https://attested.lebrel.ai/v1/images/generations, model
    lebrel/chroma1-hd, one portrait image per request, returned as WebP
    inside data[0].b64_json (n=1, response_format=b64_json — the only
    values the endpoint accepts). Any width/height is read by its
    proportions, so a 720x1280 request draws portrait (hd: 1216x1792).
    Prompt limit 4,000 chars. $0.009/image flat, hd and standard alike.

    Images are ALWAYS paid: the free daily window and a free trial's
    credit never cover them — a paid plan's monthly credit pays first,
    then the prepaid balance. Every request carries an Idempotency-Key:
    a retry with the same key returns the same image and is charged once;
    a 503 makes no charge, a 409 (key already used) needs a fresh key,
    and a 400 content_policy_violation IS charged even though nothing
    is drawn (docs, lebrel.ai/docs, "Images").

    Live status 27 Nov 2026: endpoint + auth path VERIFIED (a request
    with the registered key reaches the billing check), but this account
    has no prepaid balance that pays for images — the API answers HTTP
    402 insufficient_quota ("Insufficient prepaid credit"). A 402 is
    terminal here: it needs funds, not another attempt, so it is never
    retried. Auth uses the registered custom.lebrel connection (surrogate
    swapped only for requests to the attested host); the key never
    appears in code, env vars, arguments or logs. References are ignored
    (text-to-image only).
    """

    name = "lebrel/chroma1-hd"
    can_render = True
    ENDPOINT = "https://attested.lebrel.ai/v1/images/generations"
    MAX_PROMPT_CHARS = 4000
    PRICE_USD_PER_IMAGE = 0.009

    def __init__(self, s: Settings):
        self.s = s
        if self.s.lebrel_image_quality not in ("hd", "standard"):
            raise ProviderError(
                f"LEBREL_IMAGE_QUALITY must be 'hd' or 'standard', "
                f"got {self.s.lebrel_image_quality!r}")
        self.last_request_id: str | None = None
        self.last_size: str | None = None

    def generate(self, prompt, references, size):
        if len(prompt) > self.MAX_PROMPT_CHARS:
            raise ProviderError(
                f"lebrel prompt is {len(prompt)} chars; the image endpoint "
                f"accepts at most {self.MAX_PROMPT_CHARS}")
        w, h = size
        body = {"model": self.s.lebrel_image_model, "prompt": prompt,
                "size": f"{w}x{h}", "quality": self.s.lebrel_image_quality,
                "n": 1, "response_format": "b64_json"}
        idem_key = uuid.uuid4().hex
        payload, headers = None, {}
        for attempt in range(3):
            try:
                payload, headers = self._request(body, idem_key, attempt)
                break
            except _Retry as r:
                if attempt == 2:
                    raise ProviderError(
                        f"lebrel image request failed after 3 attempts: {r}") from r
                if r.new_key:
                    idem_key = uuid.uuid4().hex
                time.sleep(min(r.wait, 60.0))
        if payload is None:  # pragma: no cover - loop always breaks or raises
            raise ProviderError("lebrel image request failed (unreachable)")
        try:
            item = payload["data"][0]
        except (KeyError, IndexError, TypeError):
            raise ProviderError(f"lebrel returned no image data: {str(payload)[:200]}") from None
        self.last_request_id = headers.get("X-Request-ID")
        self.last_size = item.get("size")
        b64 = item.get("b64_json")
        if b64:
            try:
                raw = base64.b64decode(b64)
            except Exception as e:
                raise ProviderError("lebrel returned undecodable image data") from e
        elif item.get("url"):
            raw = self._download(item["url"])
        else:
            raise ProviderError(f"lebrel returned no image bytes: {str(item)[:200]}")
        if len(raw) < 1000:
            raise ProviderError(
                f"lebrel returned a suspiciously small payload ({len(raw)} bytes)")
        return normalize_image(raw, size)

    def _request(self, body: dict, idem_key: str, attempt: int):
        """One POST. Returns (payload, headers) on HTTP 200.

        Raises _Retry for transient failures (429 respects Retry-After,
        5xx / network errors back off, 409 needs a fresh idempotency
        key) and ProviderError for terminal ones (401/403/402/404/400
        and other 4xx are never retried).
        """
        import sys
        sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        try:
            from dynamic_credentials import add_surrogate_to_request
        except ImportError as e:
            raise ProviderError(
                "lebrel credential helper is missing "
                "(dynamic_credentials not importable)") from e
        req = urllib.request.Request(
            self.ENDPOINT, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Idempotency-Key": idem_key},
            method="POST")
        try:
            add_surrogate_to_request(req, "custom.lebrel",
                                     allowed_hosts=["attested.lebrel.ai"])
        except Exception as e:
            raise ProviderError(f"lebrel credential could not be applied: {e}") from e
        try:
            with urllib.request.build_opener(_NoRedirect()).open(
                    req, timeout=self.s.http_timeout) as r:
                return json.loads(r.read()), r.headers
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode("utf-8", "replace")
            if e.code in (401, 403):
                raise ProviderError(
                    "lebrel rejected the key (HTTP "
                    f"{e.code}); check the registered custom.lebrel "
                    f"credential: {detail}") from e
            if e.code == 402:
                raise ProviderError(
                    "lebrel has no prepaid balance for images (HTTP 402 "
                    f"insufficient_quota: {detail}). Images are always paid "
                    "($0.009 each) — top up the account; the free daily "
                    "window and trial credit do not cover them.") from e
            if e.code == 404:
                raise ProviderError(
                    "lebrel image endpoint/model not found (HTTP 404: "
                    f"{detail}); check the model id and path") from e
            if e.code == 400:
                raise ProviderError(
                    "lebrel refused the image request (HTTP 400: "
                    f"{detail}) — a content_policy_violation is charged "
                    "even though nothing is drawn") from e
            if e.code == 409:
                raise _Retry(f"HTTP 409: {detail}", 1.0, new_key=True) from e
            if e.code == 429:
                raise _Retry(f"HTTP 429: {detail}", _retry_after(e.headers)) from e
            if e.code in (500, 502, 503, 504):
                raise _Retry(f"HTTP {e.code}: {detail}", float(2**attempt)) from e
            raise ProviderError(f"lebrel image request failed (HTTP {e.code}: {detail})") from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise _Retry(f"network error: {e}", float(2**attempt)) from e

    @staticmethod
    def _download(url: str) -> bytes:
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError) as e:
            raise ProviderError(f"lebrel image URL could not be downloaded: {e}") from e

    def review(self, image, checklist):
        return None  # a generator cannot judge pictures; only the automated checks run


class LebrelText:
    """Lebrel text API (attested.lebrel.ai): OpenAI-shape chat completions.

    POST https://attested.lebrel.ai/v1/chat/completions, model
    lebrel/deepseek-v4.1-flash-uncensored (default; override with
    LEBREL_TEXT_MODEL, e.g. deepseek/deepseek-v4.1-flash). Text-only
    output; the uncensored model accepts image input but the engine
    sends text only. $0.15/1M input, $0.60/1M output (flash pricing).
    Unlike images, text IS covered by the trial credit and the free
    daily window (22:00-02:00 WIB).

    Auth uses the registered custom.lebrel connection (surrogate
    swapped only for requests to the attested host); the key never
    appears in code, env vars, arguments or logs. Verified live
    29 Nov 2026 (tiny JSON call returned {"ok": true}).
    """

    ENDPOINT = "https://attested.lebrel.ai/v1/chat/completions"

    def __init__(self, s: Settings):
        self.s, self.name = s, s.lebrel_text_model

    def complete_json(self, task, system, user, payload):
        body = {
            "model": self.s.lebrel_text_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
        }
        r = self._request(body)
        try:
            return _loads(r["choices"][0]["message"]["content"])
        except (KeyError, IndexError):
            raise ProviderError(f"unexpected Lebrel response shape: {str(r)[:200]}") from None

    def complete_text(self, system: str, user: str) -> str:
        """Plain-text completion (no JSON mode): for the concept/production
        agents, whose prompts ask for markdown, not JSON."""
        body = {
            "model": self.s.lebrel_text_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        r = self._request(body)
        try:
            content = r["choices"][0]["message"]["content"]
        except (KeyError, IndexError):
            raise ProviderError(f"unexpected Lebrel response shape: {str(r)[:200]}") from None
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("lebrel returned empty text")
        return content

    def _request(self, body: dict) -> dict:
        """One POST with retries on 429/5xx. Terminal errors raise ProviderError."""
        import sys
        sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        try:
            from dynamic_credentials import add_surrogate_to_request
        except ImportError as e:
            raise ProviderError(
                "lebrel credential helper is missing "
                "(dynamic_credentials not importable)") from e
        last = ""
        for attempt in range(3):
            req = urllib.request.Request(
                self.ENDPOINT, data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            try:
                add_surrogate_to_request(req, "custom.lebrel",
                                         allowed_hosts=["attested.lebrel.ai"])
            except Exception as e:
                raise ProviderError(f"lebrel credential could not be applied: {e}") from e
            try:
                with urllib.request.build_opener(_NoRedirect()).open(
                        req, timeout=self.s.http_timeout) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                detail = e.read()[:300].decode("utf-8", "replace")
                last = f"HTTP {e.code}: {detail}"
                if e.code in (401, 403):
                    raise ProviderError(
                        "lebrel rejected the key (HTTP "
                        f"{e.code}); check the registered custom.lebrel "
                        f"credential: {detail}") from e
                if e.code == 402:
                    raise ProviderError(
                        "lebrel has no credit left for text (HTTP 402 "
                        f"insufficient_quota: {detail}). Text is covered by "
                        "the trial credit and the free daily window "
                        "(22:00-02:00 WIB) — check the balance or wait for "
                        "the window.") from e
                if e.code == 404:
                    raise ProviderError(
                        "lebrel text endpoint/model not found (HTTP 404: "
                        f"{detail}); check the model id and path") from e
                if e.code == 400:
                    raise ProviderError(
                        f"lebrel refused the text request (HTTP 400: {detail})") from e
                if e.code in (429, 500, 502, 503, 504):
                    time.sleep(float(2**attempt))
                    continue
                raise ProviderError(f"lebrel text request failed (HTTP {e.code}: {detail})") from e
            except (urllib.error.URLError, TimeoutError) as e:
                last = f"network error: {e}"
                time.sleep(float(2**attempt))
        raise ProviderError(f"lebrel text request failed after 3 attempts: {last}")


def make_text(s: Settings):
    """v3: the only text provider is Lebrel. Any other value fails loudly —
    production must never silently fall back to a fake provider."""
    if s.text_provider != "lebrel":
        raise ProviderError(
            f"unsupported text provider {s.text_provider!r} — v3 only supports 'lebrel'")
    return LebrelText(s)


def make_image(s: Settings):
    try:
        return {"gemini": lambda: GeminiImage(s), "openrouter": lambda: OpenRouterImage(s),
                "pollinations": lambda: PollinationsImage(s),
                "lebrel": lambda: LebrelImage(s)}[s.image_provider]()
    except KeyError:
        raise ProviderError(
            f"unsupported image provider {s.image_provider!r}") from None


def make_tts(s: Settings):
    if s.tts_provider != "edge-tts":
        raise ProviderError(
            f"unsupported tts provider {s.tts_provider!r} — v3 only supports 'edge-tts'")
    return TTSAdapter(s)
