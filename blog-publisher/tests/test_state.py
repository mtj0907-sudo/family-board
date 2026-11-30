from datetime import date

from blogpub.state import is_done, is_publish_day, mark_attempted, mark_done, was_attempted


def test_is_publish_day_weekdays_true():
    for d in (1, 2, 3, 4, 7):  # 2026-12-01 화 ... 12-07 월
        assert is_publish_day(date(2026, 12, d)) is True


def test_is_publish_day_weekend_false():
    assert is_publish_day(date(2026, 12, 5)) is False  # 토
    assert is_publish_day(date(2026, 12, 6)) is False  # 일


def test_done_roundtrip(tmp_path):
    assert is_done(tmp_path, "2026-12-01_아이랑 나들이") is False
    mark_done(tmp_path, "2026-12-01_아이랑 나들이", "draft")
    assert is_done(tmp_path, "2026-12-01_아이랑 나들이") is True
    assert is_done(tmp_path, "2026-12-02_아이랑 맛집") is False


def test_mark_done_creates_state_dir(tmp_path):
    target = tmp_path / "nested" / "state"
    mark_done(target, "f", "published")
    assert is_done(target, "f") is True


def test_attempted_roundtrip_is_separate_from_done(tmp_path):
    assert was_attempted(tmp_path, "f") is False
    mark_attempted(tmp_path, "f")
    assert was_attempted(tmp_path, "f") is True
    assert is_done(tmp_path, "f") is False
