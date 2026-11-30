from datetime import date
from pathlib import Path


def is_publish_day(today: date) -> bool:
    return today.weekday() < 5


def _marker(state_dir: Path, folder_name: str) -> Path:
    return Path(state_dir) / f"{folder_name}.done"


def is_done(state_dir: Path, folder_name: str) -> bool:
    return _marker(state_dir, folder_name).exists()


def mark_done(state_dir: Path, folder_name: str, result: str) -> None:
    Path(state_dir).mkdir(parents=True, exist_ok=True)
    _marker(state_dir, folder_name).write_text(result, encoding="utf-8")


def _attempt_marker(state_dir: Path, folder_name: str) -> Path:
    return Path(state_dir) / f"{folder_name}.attempted"


def was_attempted(state_dir: Path, folder_name: str) -> bool:
    return _attempt_marker(state_dir, folder_name).exists()


def mark_attempted(state_dir: Path, folder_name: str) -> None:
    """발행(publish) 시도 직전에 남긴다. 성공 여부를 모르는 채 죽어도 같은 글을 또 발행하지 않기 위함."""
    Path(state_dir).mkdir(parents=True, exist_ok=True)
    _attempt_marker(state_dir, folder_name).write_text("attempted", encoding="utf-8")
