from __future__ import annotations

import argparse
import sys
from pathlib import Path

from bing_rewardd.browser import (
    BING_SIGN_IN_URL,
    BING_URL,
    BrowserConfig,
    default_storage_state_path,
    launch_browser,
    open_url,
)
from bing_rewardd.rewards import NotLoggedInError, RewardsSidebarError, guide_tasks, open_rewards_sidebar


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bing-rewardd",
        description="Open Bing, complete visible Microsoft Rewards tasks, and claim available bonus points.",
    )
    parser.add_argument(
        "--slow-mo",
        type=int,
        default=0,
        help="Optional Playwright slow motion delay in milliseconds.",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--screenshot-dir",
        type=Path,
        help="Optional directory for a final browser screenshot.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run the browser in headless mode (no visible window).",
    )
    parser.add_argument(
        "--storage-state",
        type=Path,
        default=default_storage_state_path(),
        help="Load cookies and localStorage from a Playwright storage-state JSON file.",
    )
    parser.add_argument(
        "--save-storage-state",
        type=Path,
        help="Save the current cookies and localStorage to a Playwright storage-state JSON file.",
    )
    parser.add_argument(
        "--extra-args",
        nargs="*",
        help="Extra arguments to pass to the browser (e.g. --extra-args --no-sandbox).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser(
        "tasks",
        help="Detect and complete visible Rewards tasks, then claim available bonus points.",
    )
    subparsers.add_parser(
        "login",
        help="Sign in manually and save verified Rewards login state.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    manual_login = args.command == "login"
    if manual_login and args.headless:
        parser.error("login requires a visible browser")
    config = BrowserConfig(
        headless=args.headless,
        slow_mo_ms=args.slow_mo,
        extra_args=args.extra_args or [],
        storage_state=None if manual_login else args.storage_state,
    )

    with launch_browser(config) as context:
        page = open_url(context, BING_SIGN_IN_URL if manual_login else BING_URL)

        completed = False
        try:
            if args.command == "tasks":
                guide_tasks(page)
            else:
                try:
                    input("Complete Microsoft sign-in in the browser, then press Enter here to verify and save. ")
                except (EOFError, KeyboardInterrupt):
                    raise NotLoggedInError("Sign-in canceled. Run 'bing-rewardd login' from an interactive terminal.") from None
                open_rewards_sidebar(page)
            completed = True
        except (NotLoggedInError, RewardsSidebarError) as exc:
            print(f"[!] {exc}", file=sys.stderr)
            return 1
        finally:
            if args.screenshot_dir:
                _save_final_screenshot(page, args.screenshot_dir)
            save_path = args.save_storage_state or args.storage_state
            if save_path and completed:
                save_path.parent.mkdir(parents=True, exist_ok=True)
                context.storage_state(path=str(save_path))
                if manual_login:
                    print(f"Saved verified Rewards login state to {save_path}")

    return 0


def _save_final_screenshot(page, screenshot_dir: Path) -> None:
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    try:
        page.wait_for_timeout(3000)
    except Exception:
        pass
    page.screenshot(path=str(screenshot_dir / "final.png"), full_page=True)


if __name__ == "__main__":
    raise SystemExit(main())
