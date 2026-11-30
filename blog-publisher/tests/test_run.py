import json
from datetime import date
from pathlib import Path

import pytest

from blogpub.config import Config
from blogpub.naver import LoginRequired
from blogpub.run import Deps, run
from blogpub.state import is_done

TUE = date(2026, 12, 1)
SAT = date(2026, 12, 5)
TITLE = "대구 아이랑 가볼만한곳 정리"
GOOD = {
    "date": "2026-12-01", "category": "아이랑 나들이", "title": TITLE,
    "body": "## 소제목\n\n본문 문단입니다.", "hashtags": ["#주말엔아빠가운전"],
    "image_prompt": "family car on a hill road",
}


class Rec:
    def __init__(self, image="ok", publish_exc=None):
        self.published = []
        self.mails = []
        self.image = image
        self.publish_exc = publish_exc
        self.sleeps = 0
        self.on_sleep = None
        self.image_calls = 0

    def publish(self, post, image, mode, profile_dir, blog_id):
        if self.publish_exc:
            raise self.publish_exc
        self.published.append((post.title, image, mode))
        return "draft" if mode == "draft" else "published"

    def sleep(self, seconds):
        self.sleeps += 1
        if self.on_sleep:
            self.on_sleep(self.sleeps)

    def make_image(self, prompt, out):
        self.image_calls += 1
        if self.image is None:
            return None
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"\x89PNG\r\n\x1a\n")
        return out

    def notify(self, subject, body, cfg):
        self.mails.append((subject, body))

    def deps(self):
        return Deps(publish=self.publish, make_image=self.make_image, notify=self.notify, sleep=self.sleep)


def make_cfg(tmp_path, mode="draft", forbidden=()):
    return Config(
        mode=mode, drive_dir=tmp_path / "drive", state_dir=tmp_path / "state",
        profile_dir=tmp_path / "profile", out_dir=tmp_path / "out", blog_id="x",
        forbidden_terms=list(forbidden), mail_to="t@e.com", mail_from="f@e.com",
        smtp_host="h", smtp_port=465,
    )


def add_post(tmp_path, today="2026-12-01", **over):
    d = tmp_path / "drive" / f"{today}_아이랑 나들이"
    d.mkdir(parents=True, exist_ok=True)
    (d / "post.json").write_text(json.dumps({**GOOD, **over}, ensure_ascii=False), encoding="utf-8")
    return d


def test_weekend_returns_skipped_and_sends_nothing(tmp_path):
    r = Rec()
    add_post(tmp_path, "2026-12-05")
    assert run(make_cfg(tmp_path), SAT, r.deps()) == "skipped_weekend"
    assert r.published == [] and r.mails == []


def test_missing_folder_notifies_and_returns_no_folder(tmp_path):
    r = Rec()
    (tmp_path / "drive").mkdir()
    assert run(make_cfg(tmp_path), TUE, r.deps()) == "no_folder"
    assert len(r.mails) == 1 and r.published == []


def test_already_done_does_nothing(tmp_path):
    r = Rec()
    d = add_post(tmp_path)
    cfg = make_cfg(tmp_path)
    (cfg.state_dir).mkdir(parents=True)
    (cfg.state_dir / f"{d.name}.done").write_text("draft")
    assert run(cfg, TUE, r.deps()) == "skipped_done"
    assert r.published == [] and r.mails == []


def test_second_run_same_day_does_not_publish_twice(tmp_path):
    r = Rec()
    add_post(tmp_path)
    cfg = make_cfg(tmp_path)
    assert run(cfg, TUE, r.deps()) == "draft"
    assert run(cfg, TUE, r.deps()) == "skipped_done"
    assert len(r.published) == 1


def test_validation_problem_forces_draft_even_in_publish_mode(tmp_path):
    r = Rec()
    add_post(tmp_path, body="본문 TODO 남음")
    assert run(make_cfg(tmp_path, mode="publish"), TUE, r.deps()) == "draft"
    assert r.published[0][2] == "draft"
    assert "TODO" in r.mails[0][1]


def test_image_failure_forces_draft_and_notifies(tmp_path):
    r = Rec(image=None)
    add_post(tmp_path)
    assert run(make_cfg(tmp_path, mode="publish"), TUE, r.deps()) == "draft"
    assert r.published[0][1] is None and r.published[0][2] == "draft"
    assert "이미지" in r.mails[0][1]


def test_login_required_notifies_and_does_not_mark_done(tmp_path):
    r = Rec(publish_exc=LoginRequired("x"))
    d = add_post(tmp_path)
    cfg = make_cfg(tmp_path)
    assert run(cfg, TUE, r.deps()) == "failed"
    assert not is_done(cfg.state_dir, d.name)
    assert "로그인" in r.mails[0][1]


def test_publish_exception_does_not_mark_done_so_rerun_retries(tmp_path):
    r = Rec(publish_exc=RuntimeError("editor changed"))
    d = add_post(tmp_path)
    cfg = make_cfg(tmp_path)
    assert run(cfg, TUE, r.deps()) == "failed"
    assert not is_done(cfg.state_dir, d.name)
    r.publish_exc = None
    assert run(cfg, TUE, r.deps()) == "draft"


def test_success_marks_done_and_notifies_with_mode(tmp_path):
    r = Rec()
    d = add_post(tmp_path)
    cfg = make_cfg(tmp_path, mode="publish")
    assert run(cfg, TUE, r.deps()) == "published"
    assert is_done(cfg.state_dir, d.name)
    assert "published" in r.mails[0][1] or "발행" in r.mails[0][1]


def test_notification_subject_never_contains_post_title(tmp_path):
    for rec in (Rec(), Rec(image=None), Rec(publish_exc=LoginRequired("x"))):
        add_post(tmp_path)
        cfg = make_cfg(tmp_path)
        run(cfg, TUE, rec.deps())
        assert rec.mails and all(TITLE not in s for s, _ in rec.mails)
        for p in (cfg.state_dir,):
            for f in p.glob("*") if p.exists() else []:
                f.unlink()


def test_broken_post_json_notifies_and_fails(tmp_path):
    r = Rec()
    d = add_post(tmp_path)
    (d / "post.json").write_text("{not json", encoding="utf-8")
    assert run(make_cfg(tmp_path), TUE, r.deps()) == "failed"
    assert len(r.mails) == 1


# ---- 최종 리뷰 수정 (I-1 ~ I-6) ----
def test_publish_mode_rerun_after_attempt_forces_draft(tmp_path):
    """I-1: 발행을 시도한 날 재실행하면 같은 글을 또 발행하지 않는다."""
    r = Rec(publish_exc=RuntimeError("after click"))
    add_post(tmp_path)
    cfg = make_cfg(tmp_path, mode="publish")
    assert run(cfg, TUE, r.deps()) == "failed"
    r.publish_exc = None
    assert run(cfg, TUE, r.deps()) == "draft"
    assert r.published[-1][2] == "draft"
    assert "이미" in r.mails[-1][1]


def test_failure_mail_in_publish_mode_warns_possibly_published(tmp_path):
    r = Rec(publish_exc=RuntimeError("x"))
    add_post(tmp_path)
    run(make_cfg(tmp_path, mode="publish"), TUE, r.deps())
    assert "올라갔을 수 있" in r.mails[0][1]


def test_failure_mail_does_not_claim_automatic_retry(tmp_path):
    """I-3: 자동 재시도는 없으므로 있다고 말하면 안 된다."""
    r = Rec(publish_exc=RuntimeError("x"))
    add_post(tmp_path)
    run(make_cfg(tmp_path), TUE, r.deps())
    assert "다시 시도합니다" not in r.mails[0][1]
    assert "수동" in r.mails[0][1]


def test_unprocessed_previous_folder_is_listed_in_notification(tmp_path):
    """I-3: 놓친 이전 글이 조용히 사라지지 않고 알림에 나온다."""
    r = Rec()
    add_post(tmp_path, "2026-11-30")  # 월요일 글, 처리 기록 없음
    add_post(tmp_path)  # 화요일 글
    run(make_cfg(tmp_path), TUE, r.deps())
    assert "2026-11-30" in r.mails[0][1]


def test_missing_folder_waits_for_drive_sync_then_publishes(tmp_path):
    """I-4: 드라이브 동기화가 늦어도 기다렸다가 올린다."""
    r = Rec()
    (tmp_path / "drive").mkdir()
    r.on_sleep = lambda n: add_post(tmp_path) if n == 2 else None
    cfg = make_cfg(tmp_path)
    assert run(cfg, TUE, r.deps()) == "draft"
    assert r.sleeps == 2
    assert len(r.published) == 1


def test_exception_outside_publish_notifies_and_fails(tmp_path):
    """I-5: 예상 못 한 예외도 조용히 죽지 않는다."""
    r = Rec()
    add_post(tmp_path)

    def boom(prompt, out):
        raise OSError("disk full")

    deps = r.deps()
    deps = Deps(publish=deps.publish, make_image=boom, notify=deps.notify, sleep=deps.sleep)
    assert run(make_cfg(tmp_path), TUE, deps) == "failed"
    assert len(r.mails) == 1


def test_forbidden_term_in_image_prompt_skips_image_generation(tmp_path):
    """I-6: 금지 문자열이 든 프롬프트는 외부 이미지 서비스로 보내지 않는다."""
    r = Rec()
    add_post(tmp_path, image_prompt="logo of secret-co office")
    assert run(make_cfg(tmp_path, forbidden=["secret-co"]), TUE, r.deps()) == "draft"
    assert r.image_calls == 0
