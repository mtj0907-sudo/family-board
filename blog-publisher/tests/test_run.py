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

    def publish(self, post, image, mode, profile_dir, blog_id):
        if self.publish_exc:
            raise self.publish_exc
        self.published.append((post.title, image, mode))
        return "draft" if mode == "draft" else "published"

    def make_image(self, prompt, out):
        if self.image is None:
            return None
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"\x89PNG\r\n\x1a\n")
        return out

    def notify(self, subject, body, cfg):
        self.mails.append((subject, body))

    def deps(self):
        return Deps(publish=self.publish, make_image=self.make_image, notify=self.notify)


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
