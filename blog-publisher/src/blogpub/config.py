import tomllib
from dataclasses import dataclass
from pathlib import Path

MODES = ("draft", "publish")


@dataclass(frozen=True)
class Config:
    mode: str
    drive_dir: Path
    state_dir: Path
    profile_dir: Path
    out_dir: Path
    blog_id: str
    forbidden_terms: list[str]
    mail_to: str
    mail_from: str
    smtp_host: str
    smtp_port: int
    folder_wait_seconds: int = 600  # 드라이브 동기화를 기다리는 최대 시간


def load_config(path: Path) -> Config:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    mode = data["mode"]
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")

    def p(key: str) -> Path:
        return Path(data[key]).expanduser()

    return Config(
        mode=mode,
        drive_dir=p("drive_dir"),
        state_dir=p("state_dir"),
        profile_dir=p("profile_dir"),
        out_dir=p("out_dir"),
        blog_id=data["blog_id"],
        forbidden_terms=list(data.get("forbidden_terms", [])),
        mail_to=data["mail_to"],
        mail_from=data["mail_from"],
        smtp_host=data["smtp_host"],
        smtp_port=int(data["smtp_port"]),
        folder_wait_seconds=int(data.get("folder_wait_seconds", 600)),
    )
