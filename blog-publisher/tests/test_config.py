from pathlib import Path

import pytest

from blogpub.config import load_config

EXAMPLE = Path(__file__).resolve().parent.parent / "config.example.toml"


def _write(tmp_path, mode):
    p = tmp_path / "c.toml"
    p.write_text(
        f'''mode = "{mode}"
drive_dir = "~/drive/blog-posts"
state_dir = "~/state"
profile_dir = "~/profile"
out_dir = "~/out"
blog_id = "x"
forbidden_terms = ["secret-co"]
mail_to = "a@example.com"
mail_from = "b@example.com"
smtp_host = "smtp.example.com"
smtp_port = 465
''',
        encoding="utf-8",
    )
    return p


def test_mode_must_be_draft_or_publish(tmp_path):
    with pytest.raises(ValueError):
        load_config(_write(tmp_path, "auto"))


def test_default_example_loads():
    assert load_config(EXAMPLE).mode == "draft"


def test_paths_expand_user(tmp_path):
    cfg = load_config(_write(tmp_path, "draft"))
    assert "~" not in str(cfg.drive_dir)
    assert cfg.forbidden_terms == ["secret-co"]
