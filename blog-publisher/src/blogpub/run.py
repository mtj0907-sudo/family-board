import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable

from blogpub.config import Config
from blogpub.naver import LoginRequired
from blogpub.post import PostError, find_today_folder, load_post, validate_post
from blogpub.state import is_done, is_publish_day, mark_done

log = logging.getLogger(__name__)
SUBJECT = "[블로그 자동 발행] 결과"  # 글 제목은 제목줄에 넣지 않는다


@dataclass(frozen=True)
class Deps:
    publish: Callable[..., str]  # (post, image, mode, profile_dir, blog_id) -> "draft"|"published"
    make_image: Callable[[str, Path], Path | None]  # (image_prompt, out_path) -> Path | None
    notify: Callable[[str, str, Config], None]


def run(cfg: Config, today: date, deps: Deps) -> str:
    if not is_publish_day(today):
        return "skipped_weekend"

    folder = find_today_folder(cfg.drive_dir, today)
    if folder is None:
        deps.notify(SUBJECT, f"{today.isoformat()} 글 폴더가 없어 아무것도 올리지 않았습니다. 클라우드 글 작성 작업을 확인하세요.", cfg)
        return "no_folder"
    if is_done(cfg.state_dir, folder.name):
        return "skipped_done"

    try:
        post = load_post(folder)
    except PostError as e:
        deps.notify(SUBJECT, f"글 파일을 읽지 못해 올리지 않았습니다: {e}", cfg)
        return "failed"

    mode = cfg.mode
    notes: list[str] = []
    problems = validate_post(post, cfg.forbidden_terms)
    if problems:
        mode = "draft"
        notes.append("검증 문제로 임시저장만 했습니다: " + "; ".join(problems))

    image = deps.make_image(post.image_prompt, cfg.out_dir / f"{folder.name}.png")
    if image is None:
        mode = "draft"
        notes.append("이미지 생성에 모두 실패해 글만 임시저장했습니다. 사진을 직접 넣어 주세요.")

    try:
        result = deps.publish(post, image, mode, cfg.profile_dir, cfg.blog_id)
    except LoginRequired as e:
        deps.notify(SUBJECT, f"네이버 로그인이 필요합니다({e}). 'python -m blogpub login' 으로 다시 로그인하세요.", cfg)
        return "failed"
    except Exception as e:
        log.exception("publish failed")
        deps.notify(SUBJECT, f"발행 중 오류가 나서 완료 처리하지 않았습니다(다음 실행에서 다시 시도합니다): {e}", cfg)
        return "failed"

    mark_done(cfg.state_dir, folder.name, result)
    label = "임시저장" if result == "draft" else "발행"
    deps.notify(SUBJECT, "\n".join([f"{label} 완료 ({result}): {post.title}", *notes]), cfg)
    return result
