"""네이버 블로그 에디터(SmartEditor) 자동 입력.

주의: 이 파일의 SELECTORS 와 화면 흐름은 이 클라우드 환경이 네이버에 접속할 수 없어
실제 화면으로 검증하지 못했다. PC에서 `python -m blogpub login` 후 draft 모드로
샘플 글을 넣어 보며 SELECTORS 를 맞춘다(계획 Task 5 Step 5). 네이버 화면이 바뀌면
이 파일의 SELECTORS 만 고치면 되도록 셀렉터는 한곳에 모았다.
"""
import logging
from dataclasses import dataclass
from pathlib import Path

from blogpub.post import Post

log = logging.getLogger(__name__)

WRITE_URL = "https://blog.naver.com/{blog_id}/postwrite"
SELECTORS = {  # UNVERIFIED — PC 검증 때 조정
    "editor_iframe": "iframe#mainFrame",
    "title": ".se-title-text",
    "body": ".se-component.se-text .se-text-paragraph",
    "image_button": "button.se-image-toolbar-button",
    "category_button": "[class*='category'] button",
    "save_button": "button:has-text('저장')",
    "publish_button": "button:has-text('발행')",
    "ai_label": "label:has-text('AI 활용')",
    "resume_marker": "text=작성 중인 글",  # 이전에 중단된 글을 이어 쓰겠냐는 알림
    "resume_decline": "button:has-text('취소')",
    "saved_toast": "text=/저장(되었|했)습니다/",  # 임시저장 완료 알림 문구
    "login_marker": "input#id, form#frmNIDLogin",
    "captcha_marker": "text=자동입력 방지",
}
STEP_DELAY_MS = 120  # 에디터가 입력을 놓치지 않도록 하는 짧은 지연


class LoginRequired(Exception):
    pass


@dataclass(frozen=True)
class Block:
    kind: str  # "heading" | "paragraph"
    text: str


def body_to_blocks(body: str) -> list[Block]:
    blocks: list[Block] = []
    for chunk in body.replace("\r\n", "\n").split("\n\n"):
        chunk = chunk.strip("\n")
        if not chunk.strip():
            continue
        if chunk.startswith("## "):
            blocks.append(Block("heading", chunk[3:].strip()))
        else:
            blocks.append(Block("paragraph", chunk.strip()))
    return blocks


def _launch(p, profile_dir: Path):
    return p.chromium.launch_persistent_context(str(profile_dir), headless=False)


def _root(page):
    """에디터가 iframe 안에 있으면 그 안을, 아니면 페이지를 돌려준다."""
    if page.locator(SELECTORS["editor_iframe"]).count():
        return page.frame_locator(SELECTORS["editor_iframe"])
    return page


def _check_login(page) -> None:
    if "nid.naver.com" in page.url or page.locator(SELECTORS["login_marker"]).count():
        raise LoginRequired("네이버 로그인이 필요합니다")
    if page.locator(SELECTORS["captcha_marker"]).count():
        raise LoginRequired("캡차/추가 인증이 필요합니다")


def _decline_resume_prompt(page, root) -> None:
    """이전 실행이 중간에 끊겼다면 에디터가 이어쓰기를 묻는다. 항상 거절해 새 글로 시작한다."""
    if root.locator(SELECTORS["resume_marker"]).count():
        root.locator(SELECTORS["resume_decline"]).first.click()
        page.wait_for_timeout(500)


def login_interactive(profile_dir: Path, blog_id: str) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        ctx = _launch(p, profile_dir)
        page = ctx.new_page()
        page.goto("https://nid.naver.com/nidlogin.login")
        input("브라우저에서 네이버에 직접 로그인한 뒤, 이 창에서 Enter 를 누르세요: ")
        page.goto(WRITE_URL.format(blog_id=blog_id))
        _check_login(page)
        ctx.close()


def publish(post: Post, image: Path | None, mode: str, profile_dir: Path, blog_id: str) -> str:
    from playwright.sync_api import sync_playwright

    if mode not in ("draft", "publish"):
        raise ValueError(f"unknown mode: {mode}")
    with sync_playwright() as p:
        ctx = _launch(p, profile_dir)
        try:
            page = ctx.new_page()
            page.goto(WRITE_URL.format(blog_id=blog_id), wait_until="domcontentloaded")
            page.wait_for_timeout(2000)
            _check_login(page)
            root = _root(page)
            _decline_resume_prompt(page, root)

            root.locator(SELECTORS["category_button"]).first.click()
            root.get_by_text(post.category, exact=True).first.click()

            root.locator(SELECTORS["title"]).first.click()
            page.keyboard.type(post.title, delay=STEP_DELAY_MS // 4)

            root.locator(SELECTORS["body"]).first.click()
            if image is not None:
                with page.expect_file_chooser() as fc:
                    root.locator(SELECTORS["image_button"]).first.click()
                fc.value.set_files(str(image))
                page.wait_for_timeout(3000)
                root.locator(SELECTORS["body"]).last.click()
            for block in body_to_blocks(post.body):
                if block.kind == "heading":
                    page.keyboard.press("Control+b")
                    page.keyboard.type(block.text, delay=STEP_DELAY_MS // 4)
                    page.keyboard.press("Control+b")
                else:
                    page.keyboard.type(block.text, delay=STEP_DELAY_MS // 4)
                page.keyboard.press("Enter")
                page.keyboard.press("Enter")
                page.wait_for_timeout(STEP_DELAY_MS)
            page.keyboard.type(" ".join(post.hashtags))

            if mode == "draft":
                root.locator(SELECTORS["save_button"]).first.click()
                root.locator(SELECTORS["saved_toast"]).first.wait_for(timeout=15000)
                return "draft"

            root.locator(SELECTORS["publish_button"]).first.click()
            if image is not None and root.locator(SELECTORS["ai_label"]).count():
                root.locator(SELECTORS["ai_label"]).first.click()
            root.locator(SELECTORS["publish_button"]).last.click()
            page.wait_for_url("**/PostView*", timeout=30000)
            return "published"
        finally:
            ctx.close()
