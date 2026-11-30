import argparse
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from blogpub import naver
from blogpub.config import load_config
from blogpub.images import cloudflare, generate_image, pollinations
from blogpub.notify import send_notification
from blogpub.run import Deps, run


def main() -> int:
    ap = argparse.ArgumentParser(prog="blogpub")
    ap.add_argument("command", choices=["run", "login"])
    ap.add_argument("--config", required=True, type=Path)
    args = ap.parse_args()
    cfg = load_config(args.config)
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(cfg.out_dir / "run.log", encoding="utf-8"), logging.StreamHandler()],
    )
    if args.command == "login":
        naver.login_interactive(cfg.profile_dir, cfg.blog_id)
        return 0
    deps = Deps(
        publish=naver.publish,
        make_image=lambda prompt, out: generate_image(prompt, out, [pollinations, cloudflare]),
        notify=send_notification,
    )
    today = datetime.now(ZoneInfo("Asia/Seoul")).date()
    result = run(cfg, today, deps)
    logging.info("result: %s", result)
    return 0 if result not in ("failed",) else 1


if __name__ == "__main__":
    raise SystemExit(main())
