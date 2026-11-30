import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

CATEGORIES = ("아이랑 나들이", "아이랑 맛집", "가족 여행과 숙소", "주말기사 일기")
PLACEHOLDER_MARKERS = ("PLACEHOLDER", "TODO", "[사진]", "[확인 필요]")
_FIELDS = ("date", "category", "title", "body", "hashtags", "image_prompt")


class PostError(Exception):
    pass


@dataclass(frozen=True)
class Post:
    date: str
    category: str
    title: str
    body: str
    hashtags: list[str]
    image_prompt: str
    folder: Path


def load_post(folder: Path) -> Post:
    path = Path(folder) / "post.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PostError(f"post.json을 읽을 수 없습니다: {e}") from e
    missing = [k for k in _FIELDS if k not in data]
    if missing:
        raise PostError(f"post.json에 없는 항목: {', '.join(missing)}")
    for key in ("date", "category", "title", "body", "image_prompt"):
        if not isinstance(data[key], str):
            raise PostError(f"post.json의 {key} 는 문자열이어야 합니다")
    tags = data["hashtags"]
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise PostError("post.json의 hashtags 는 문자열 목록이어야 합니다")
    return Post(
        date=data["date"],
        category=data["category"],
        title=data["title"],
        body=data["body"],
        hashtags=list(data["hashtags"]),
        image_prompt=data["image_prompt"],
        folder=Path(folder),
    )


def validate_post(post: Post, forbidden_terms: list[str]) -> list[str]:
    problems: list[str] = []
    if post.category not in CATEGORIES:
        problems.append(f"알 수 없는 카테고리: {post.category}")
    if not post.title.strip():
        problems.append("제목이 비어 있습니다")
    if not post.body.strip():
        problems.append("본문이 비어 있습니다")
    text = "\n".join([post.title, post.body, " ".join(post.hashtags), post.image_prompt])
    for marker in PLACEHOLDER_MARKERS:
        if marker in text:
            problems.append(f"자리표시 문구가 남아 있습니다: {marker}")
    for term in forbidden_terms:
        if term and term in text:
            problems.append("금지 문자열이 본문에 있습니다")
            break
    return problems


def find_today_folder(drive_dir: Path, today: date) -> Path | None:
    drive_dir = Path(drive_dir)
    if not drive_dir.is_dir():
        return None
    prefix = today.isoformat() + "_"
    for child in sorted(drive_dir.iterdir()):
        if child.is_dir() and child.name.startswith(prefix):
            return child
    return None
