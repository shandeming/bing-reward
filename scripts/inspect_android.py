"""Capture the real Android UI before configuring Bing check-in automation.

Requires a running emulator and Appium with the UiAutomator2 driver.
Uses only the Python standard library. Captures may contain account data.
"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--udid", required=True, help="ADB device serial, e.g. emulator-5554")
    parser.add_argument("--launch-bing", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(".android-debug"))
    args = parser.parse_args(argv)
    opener = build_opener(ProxyHandler({}))

    def request(method: str, path: str, body: dict | None = None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = Request(
            "http://127.0.0.1:4723" + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method=method,
        )
        try:
            with opener.open(req, timeout=180) as response:
                return json.load(response)["value"]
        except HTTPError as exc:
            # Responses can contain private UI data; do not print them.
            raise RuntimeError(f"Appium {method} {path} failed (HTTP {exc.code})") from exc

    session = request(
        "POST", "/session",
        {"capabilities": {"alwaysMatch": {
            "platformName": "Android",
            "appium:automationName": "UiAutomator2",
            "appium:udid": args.udid,
            "appium:noReset": True,
            "appium:autoLaunch": False,
            "appium:newCommandTimeout": 180,
        }}},
    )
    path = "/session/" + session["sessionId"]
    try:
        if args.launch_bing:
            request("POST", path + "/appium/device/activate_app", {"appId": "com.microsoft.bing"})
            time.sleep(5)
        args.output.mkdir(parents=True, exist_ok=True)
        source = request("GET", path + "/source")
        screenshot = request("GET", path + "/screenshot")
        (args.output / "screen.xml").write_text(source, encoding="utf-8")
        (args.output / "screen.png").write_bytes(base64.b64decode(screenshot))
        print(f"Saved Android UI to {args.output.resolve()}")
    finally:
        request("DELETE", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
