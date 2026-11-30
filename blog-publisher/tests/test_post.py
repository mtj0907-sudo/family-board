import json
from datetime import date

import pytest

from blogpub.post import PostError, find_today_folder, load_post, validate_post

GOOD = {
    "date": "2026-12-01",
    "category": "아이랑 나들이",
    "title": "대구 아이랑 가볼만한곳 정리",
    "body": "## 소제목\n\n본문 문단입니다.",
    "hashtags": ["#대구", "#주말엔아빠가운전"],
    "image_prompt": "a cute illustration of a family car on a hill road",
}


def make(tmp_path, **over):
    d = tmp_path / "2026-12-01_아이랑 나들이"
    d.mkdir(exist_ok=True)
    (d / "post.json").write_text(json.dumps({**GOOD, **over}, ensure_ascii=False), encoding="utf-8")
    return d


def test_load_post_reads_all_fields(tmp_path):
    p = load_post(make(tmp_path))
    assert p.title == GOOD["title"]
    assert p.category == "아이랑 나들이"
    assert p.hashtags == GOOD["hashtags"]
    assert p.image_prompt == GOOD["image_prompt"]
    assert p.folder.name.startswith("2026-12-01")


def test_load_post_missing_field_raises_post_error(tmp_path):
    d = tmp_path / "2026-12-01_x"
    d.mkdir()
    bad = {k: v for k, v in GOOD.items() if k != "title"}
    (d / "post.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(PostError):
        load_post(d)


def test_load_post_missing_file_raises_post_error(tmp_path):
    with pytest.raises(PostError):
        load_post(tmp_path)


def test_validate_flags_unknown_category(tmp_path):
    p = load_post(make(tmp_path, category="먹방"))
    assert validate_post(p, [])


@pytest.mark.parametrize("marker", ["PLACEHOLDER", "TODO", "[사진]", "[확인 필요]"])
def test_validate_flags_placeholder_markers(tmp_path, marker):
    p = load_post(make(tmp_path, body=f"본문 {marker} 끝"))
    assert validate_post(p, [])


def test_validate_flags_forbidden_term(tmp_path):
    p = load_post(make(tmp_path, body="문의는 secret-co 로"))
    assert validate_post(p, ["secret-co"])
    assert validate_post(p, []) == []


def test_validate_flags_forbidden_term_in_title_and_hashtags(tmp_path):
    assert validate_post(load_post(make(tmp_path, title="secret-co 방문기")), ["secret-co"])
    assert validate_post(load_post(make(tmp_path, hashtags=["#secret-co"])), ["secret-co"])


@pytest.mark.parametrize("field", ["title", "body"])
def test_validate_flags_empty_title_or_body(tmp_path, field):
    p = load_post(make(tmp_path, **{field: "   "}))
    assert validate_post(p, [])


def test_validate_passes_clean_post(tmp_path):
    assert validate_post(load_post(make(tmp_path)), ["secret-co"]) == []


def test_find_today_folder_matches_date_prefix(tmp_path):
    (tmp_path / "2026-11-30_아이랑 맛집").mkdir()
    want = tmp_path / "2026-12-01_아이랑 나들이"
    want.mkdir()
    assert find_today_folder(tmp_path, date(2026, 12, 1)) == want


def test_find_today_folder_returns_none_when_absent(tmp_path):
    (tmp_path / "2026-11-30_x").mkdir()
    assert find_today_folder(tmp_path, date(2026, 12, 1)) is None
    assert find_today_folder(tmp_path / "missing", date(2026, 12, 1)) is None


def test_cloud_task_example_passes_validation(tmp_path):
    """클라우드 지침서 변경안에 적힌 post.json 예시가 실제로 읽히고 검증을 통과해야 한다."""
    import re
    from pathlib import Path

    doc = Path(__file__).resolve().parents[2] / "docs" / "superpowers" / "cloud-task-changes.md"
    m = re.search(r"```json\n(.*?)\n```", doc.read_text(encoding="utf-8"), re.S)
    assert m, "변경안에 ```json 예시 블록이 있어야 합니다"
    folder = tmp_path / "2026-12-01_아이랑 나들이"
    folder.mkdir()
    (folder / "post.json").write_text(m.group(1), encoding="utf-8")
    assert validate_post(load_post(folder), ["secret-co"]) == []


def test_load_post_rejects_null_title(tmp_path):
    with pytest.raises(PostError):
        load_post(make(tmp_path, title=None))


def test_load_post_rejects_string_hashtags(tmp_path):
    with pytest.raises(PostError):
        load_post(make(tmp_path, hashtags="#a #b"))


def test_validate_checks_image_prompt_for_forbidden_terms(tmp_path):
    p = load_post(make(tmp_path, image_prompt="secret-co building"))
    assert validate_post(p, ["secret-co"])
