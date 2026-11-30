from pathlib import Path

import pytest
import requests

from blogpub import images
from blogpub.images import ImageError, build_prompt, generate_image

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
JPG = b"\xff\xd8\xff" + b"0" * 64


def ok_provider(prompt, out: Path):
    out.write_bytes(PNG)


def failing_provider(prompt, out: Path):
    raise ImageError("down")


def test_build_prompt_adds_no_text_no_faces_suffix():
    p = build_prompt("a family car on a hill road")
    assert p.startswith("a family car on a hill road")
    assert "no text" in p and "no faces" in p and "not photorealistic" in p


def test_generate_uses_first_provider_when_ok(tmp_path):
    out = tmp_path / "img.png"
    calls = []

    def second(prompt, o):
        calls.append("second")

    assert generate_image("x", out, [ok_provider, second]) == out
    assert out.read_bytes().startswith(b"\x89PNG")
    assert calls == []


def test_generate_falls_back_to_second_on_image_error(tmp_path):
    out = tmp_path / "img.png"
    assert generate_image("x", out, [failing_provider, ok_provider]) == out


def test_generate_returns_none_when_all_fail(tmp_path):
    out = tmp_path / "img.png"
    assert generate_image("x", out, [failing_provider, failing_provider]) is None
    assert not out.exists()


def test_generate_rejects_empty_file(tmp_path):
    out = tmp_path / "img.png"

    def empty(prompt, o):
        o.write_bytes(b"")

    assert generate_image("x", out, [empty, ok_provider]) == out
    assert out.read_bytes().startswith(b"\x89PNG")


def test_generate_rejects_html_error_page(tmp_path):
    out = tmp_path / "img.png"

    def html(prompt, o):
        o.write_bytes(b"<html>rate limited</html>" * 10)

    assert generate_image("x", out, [html]) is None
    assert not out.exists()


def test_generate_catches_unexpected_provider_exceptions(tmp_path):
    out = tmp_path / "img.png"

    def boom(prompt, o):
        raise RuntimeError("network")

    assert generate_image("x", out, [boom, ok_provider]) == out


class FakeResp:
    def __init__(self, status=200, content=b"", json_data=None):
        self.status_code = status
        self.content = content
        self._json = json_data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")

    def json(self):
        return self._json


def test_pollinations_http_error_raises_image_error(tmp_path, monkeypatch):
    monkeypatch.setattr(images.requests, "get", lambda *a, **k: FakeResp(500))
    with pytest.raises(ImageError):
        images.pollinations("x", tmp_path / "o.png")


def test_pollinations_writes_image_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(images.requests, "get", lambda *a, **k: FakeResp(200, JPG))
    out = tmp_path / "o.png"
    images.pollinations("hello world", out)
    assert out.read_bytes() == JPG


def test_cloudflare_without_credentials_raises_image_error(tmp_path, monkeypatch):
    monkeypatch.delenv("CF_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CF_API_TOKEN", raising=False)
    with pytest.raises(ImageError):
        images.cloudflare("x", tmp_path / "o.png")


def test_cloudflare_decodes_base64_image(tmp_path, monkeypatch):
    import base64

    monkeypatch.setenv("CF_ACCOUNT_ID", "acc")
    monkeypatch.setenv("CF_API_TOKEN", "tok")
    data = {"result": {"image": base64.b64encode(PNG).decode()}, "success": True}
    monkeypatch.setattr(images.requests, "post", lambda *a, **k: FakeResp(200, json_data=data))
    out = tmp_path / "o.png"
    images.cloudflare("x", out)
    assert out.read_bytes() == PNG
