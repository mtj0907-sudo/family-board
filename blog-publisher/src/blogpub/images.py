import base64
import logging
import os
from pathlib import Path
from typing import Callable
from urllib.parse import quote

import requests

log = logging.getLogger(__name__)

Provider = Callable[[str, Path], None]

STYLE_SUFFIX = (
    ", flat colorful illustration, soft pastel colors, no text, no letters, "
    "no faces, no people close-up, not photorealistic"
)
TIMEOUT = 60
CF_MODEL = "@cf/black-forest-labs/flux-1-schnell"


class ImageError(Exception):
    pass


def build_prompt(image_prompt: str) -> str:
    return image_prompt.strip() + STYLE_SUFFIX


def _looks_like_image(data: bytes) -> bool:
    return (
        data.startswith(b"\x89PNG\r\n\x1a\n")
        or data.startswith(b"\xff\xd8\xff")
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


def pollinations(prompt: str, out: Path) -> None:
    url = f"https://image.pollinations.ai/prompt/{quote(prompt)}?width=1024&height=768&nologo=true"
    try:
        resp = requests.get(url, timeout=TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as e:
        raise ImageError(f"pollinations 실패: {e}") from e
    out.write_bytes(resp.content)


def cloudflare(prompt: str, out: Path) -> None:
    account = os.environ.get("CF_ACCOUNT_ID")
    token = os.environ.get("CF_API_TOKEN")
    if not account or not token:
        raise ImageError("cloudflare 자격 정보(CF_ACCOUNT_ID, CF_API_TOKEN)가 없습니다")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{CF_MODEL}"
    try:
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": prompt, "steps": 4},
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        image_b64 = resp.json()["result"]["image"]
        out.write_bytes(base64.b64decode(image_b64))
    except (requests.RequestException, KeyError, TypeError, ValueError) as e:
        raise ImageError(f"cloudflare 실패: {e}") from e


def generate_image(image_prompt: str, out_path: Path, providers: list[Provider]) -> Path | None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prompt = build_prompt(image_prompt)
    for provider in providers:
        try:
            provider(prompt, out_path)
            if out_path.exists() and _looks_like_image(out_path.read_bytes()[:16]):
                return out_path
            raise ImageError("이미지가 아닌 응답")
        except Exception as e:  # 한 서비스의 어떤 실패도 다음 서비스로 넘어가야 한다
            log.warning("image provider %s failed: %s", getattr(provider, "__name__", provider), e)
            out_path.unlink(missing_ok=True)
    return None
