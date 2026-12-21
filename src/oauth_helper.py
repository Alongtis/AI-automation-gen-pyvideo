"""One-time helper to obtain OAuth refresh tokens for YouTube and TikTok.

Usage (reads client credentials from .env or prompts for them):
    python -m src.oauth_helper youtube
    python -m src.oauth_helper tiktok

It prints an authorization URL. Open it in your browser, approve access, then
paste the full URL you were redirected to (or just the `code` value). The script
exchanges the code and prints the refresh token to put into `.env`.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlencode, urlparse

import requests

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv(*_a: object, **_kw: object) -> bool:
        return False


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _ask(env_name: str, label: str) -> str:
    val = os.environ.get(env_name, "").strip()
    if val:
        return val
    return input(f"{label} ({env_name}): ").strip()


def _extract_code(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("http"):
        qs = parse_qs(urlparse(raw).query)
        if "code" in qs:
            return qs["code"][0]
    return unquote(raw)


def youtube_flow() -> None:
    client_id = _ask("YOUTUBE_CLIENT_ID", "Google OAuth Client ID")
    client_secret = _ask("YOUTUBE_CLIENT_SECRET", "Google OAuth Client Secret")
    redirect_uri = "http://localhost"
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/youtube.upload",
        "access_type": "offline",
        "prompt": "consent",
    }
    print("\n1) Open this URL in your browser and approve access:\n")
    print("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))
    print(
        "\n2) The browser will redirect to http://localhost/?code=... "
        "(the page will fail to load - that's OK).\n"
        "   Copy the FULL address bar URL and paste it here."
    )
    code = _extract_code(input("\nRedirected URL or code: "))

    resp = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=30,
    )
    data = resp.json()
    if "refresh_token" not in data:
        print(f"\nFailed: {data}")
        sys.exit(1)
    print("\nSuccess! Add this line to .env:\n")
    print(f"YOUTUBE_REFRESH_TOKEN={data['refresh_token']}")


def tiktok_flow() -> None:
    client_key = _ask("TIKTOK_CLIENT_KEY", "TikTok Client Key")
    client_secret = _ask("TIKTOK_CLIENT_SECRET", "TikTok Client Secret")
    redirect_uri = _ask(
        "TIKTOK_REDIRECT_URI",
        "Redirect URI registered in your TikTok app (e.g. https://example.com/callback)",
    )
    state = secrets.token_urlsafe(12)
    params = {
        "client_key": client_key,
        "scope": "user.info.basic,video.publish,video.upload",
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "state": state,
    }
    print("\n1) Open this URL in your browser, log in to TikTok and approve:\n")
    print("https://www.tiktok.com/v2/auth/authorize/?" + urlencode(params, quote_via=quote))
    print(
        f"\n2) You'll be redirected to {redirect_uri}?code=...  "
        "Copy the FULL address bar URL and paste it here."
    )
    code = _extract_code(input("\nRedirected URL or code: "))

    resp = requests.post(
        "https://open.tiktokapis.com/v2/oauth/token/",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_key": client_key,
            "client_secret": client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        },
        timeout=30,
    )
    data = resp.json()
    if "refresh_token" not in data:
        print(f"\nFailed: {data}")
        sys.exit(1)
    print("\nSuccess! Add this line to .env:\n")
    print(f"TIKTOK_REFRESH_TOKEN={data['refresh_token']}")
    print(f"\n(open_id={data.get('open_id')}, refresh token valid ~{int(data.get('refresh_expires_in', 0)) // 86400} days)")


def main() -> None:
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)

    parser = argparse.ArgumentParser(description="Obtain OAuth refresh tokens")
    parser.add_argument("platform", choices=["youtube", "tiktok"])
    args = parser.parse_args()
    if args.platform == "youtube":
        youtube_flow()
    else:
        tiktok_flow()


if __name__ == "__main__":
    main()
