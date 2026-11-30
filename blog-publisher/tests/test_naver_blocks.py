from blogpub.naver import Block, body_to_blocks


def test_body_to_blocks_splits_paragraphs_on_blank_lines():
    blocks = body_to_blocks("첫 문단\n둘째 줄\n\n둘째 문단")
    assert blocks == [Block("paragraph", "첫 문단\n둘째 줄"), Block("paragraph", "둘째 문단")]


def test_body_to_blocks_marks_double_hash_lines_as_heading_and_strips_marker():
    blocks = body_to_blocks("## 🚗 가는 길 팁\n\n본문입니다")
    assert blocks[0] == Block("heading", "🚗 가는 길 팁")
    assert blocks[1] == Block("paragraph", "본문입니다")


def test_body_to_blocks_ignores_extra_blank_lines():
    blocks = body_to_blocks("\n\n\n문단 하나\n\n\n\n문단 둘\n\n")
    assert [b.text for b in blocks] == ["문단 하나", "문단 둘"]
