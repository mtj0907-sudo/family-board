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
