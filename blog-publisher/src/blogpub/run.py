import logging
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

from blogpub.config import Config
from blogpub.naver import LoginRequired
from blogpub.post import PostError, find_today_folder, load_post, validate_post
from blogpub.state import is_done, is_publish_day, mark_attempted, mark_done, was_attempted

log = logging.getLogger(__name__)
SUBJECT = "[블로그 자동 발행] 결과"  # 글 제목은 제목줄에 넣지 않는다
POLL_SECONDS = 30
LOOKBACK_DAYS = 5


@dataclass(frozen=True)
class Deps:
    publish: Callable[..., str]  # (post, image, mode, profile_dir, blog_id) -> "draft"|"published"
    make_image: Callable[[str, Path], Path | None]  # (image_prompt, out_path) -> Path | None
    notify: Callable[[str, str, Config], None]
    sleep: Callable[[float], None] = field(default=time.sleep)


def _unprocessed_note(cfg: Config, today: date) -> list[str]:
    """최근 며칠 중 처리 기록이 없는 이전 글 폴더를 알림에 적는다(자동 재발행은 하지 않는다)."""
    if not cfg.drive_dir.is_dir():
        return []
    prefixes = tuple((today - timedelta(days=i)).isoformat() + "_" for i in range(1, LOOKBACK_DAYS + 1))
    missed = [
        d.name
        for d in sorted(cfg.drive_dir.iterdir())
        if d.is_dir() and d.name.startswith(prefixes) and not is_done(cfg.state_dir, d.name)
    ]
    return ["처리되지 않은 이전 글(자동으로 올리지 않았습니다): " + ", ".join(missed)] if missed else []


def _wait_for_folder(cfg: Config, today: date, deps: Deps) -> Path | None:
    folder = find_today_folder(cfg.drive_dir, today)
    waited = 0
    while folder is None and waited < cfg.folder_wait_seconds:
        deps.sleep(POLL_SECONDS)
        waited += POLL_SECONDS
        folder = find_today_folder(cfg.drive_dir, today)
    return folder


def run(cfg: Config, today: date, deps: Deps) -> str:
    try:
        return _run(cfg, today, deps)
    except Exception as e:  # 어떤 예외도 조용히 죽지 않는다
        log.exception("unexpected failure")
        deps.notify(SUBJECT, f"예상하지 못한 오류로 중단했습니다: {e}\n자동 재시도하지 않습니다. 원인을 해결한 뒤 수동으로 실행하세요.", cfg)
        return "failed"


def _run(cfg: Config, today: date, deps: Deps) -> str:
    if not is_publish_day(today):
        return "skipped_weekend"

    pending = _unprocessed_note(cfg, today)
    folder = _wait_for_folder(cfg, today, deps)
    if folder is None:
        deps.notify(SUBJECT, "\n".join([f"{today.isoformat()} 글 폴더가 없어 아무것도 올리지 않았습니다. 클라우드 글 작성 작업과 드라이브 동기화를 확인하세요.", *pending]), cfg)
        return "no_folder"
    if is_done(cfg.state_dir, folder.name):
        return "skipped_done"

    try:
        post = load_post(folder)
    except PostError as e:
        deps.notify(SUBJECT, "\n".join([f"글 파일을 읽지 못해 올리지 않았습니다: {e}", *pending]), cfg)
        return "failed"

    mode = cfg.mode
    notes: list[str] = []
    problems = validate_post(post, cfg.forbidden_terms)
    image = None
    if problems:
        mode = "draft"
        notes.append("검증 문제로 임시저장만 했습니다: " + "; ".join(problems))
    else:
        image = deps.make_image(post.image_prompt, cfg.out_dir / f"{folder.name}.png")
        if image is None:
            mode = "draft"
            notes.append("이미지 생성에 모두 실패해 글만 임시저장했습니다. 사진을 직접 넣어 주세요.")

    if mode == "publish":
        if was_attempted(cfg.state_dir, folder.name):
            mode = "draft"
            notes.append("이전 실행에서 이미 발행을 시도한 기록이 있어 중복 발행을 막기 위해 임시저장만 했습니다. 블로그에 이미 올라갔는지 확인하세요.")
        else:
            mark_attempted(cfg.state_dir, folder.name)

    try:
        result = deps.publish(post, image, mode, cfg.profile_dir, cfg.blog_id)
    except LoginRequired as e:
        deps.notify(SUBJECT, "\n".join([f"네이버 로그인이 필요합니다({e}). 'python -m blogpub login' 으로 다시 로그인한 뒤 수동으로 다시 실행하세요.", *pending]), cfg)
        return "failed"
    except Exception as e:
        log.exception("publish failed")
        msg = f"발행 중 오류가 나서 완료 처리하지 않았습니다: {e}\n자동 재시도하지 않습니다. 원인을 해결한 뒤 수동으로 실행하세요."
        if mode == "publish":
            msg += "\n발행 버튼을 누른 뒤 오류가 났다면 글이 이미 블로그에 올라갔을 수 있으니 먼저 블로그를 확인하세요. 같은 날 다시 실행하면 임시저장만 합니다."
        deps.notify(SUBJECT, "\n".join([msg, *pending]), cfg)
        return "failed"

    mark_done(cfg.state_dir, folder.name, result)
    label = "임시저장" if result == "draft" else "발행"
    deps.notify(SUBJECT, "\n".join([f"{label} 완료 ({result}): {post.title}", *notes, *pending]), cfg)
    return result
