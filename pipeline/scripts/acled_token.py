#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen


TOKEN_URL = "https://acleddata.com/oauth/token"


def main() -> int:
    email = os.getenv("ACLED_EMAIL")
    password = os.getenv("ACLED_PASSWORD")
    if not email or not password:
        print("ACLED_EMAIL and ACLED_PASSWORD must be set in the environment.")
        return 2

    payload = urlencode(
        {
            "username": email,
            "password": password,
            "grant_type": "password",
            "client_id": "acled",
        }
    ).encode("utf-8")

    req = Request(
        TOKEN_URL,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )

    with urlopen(req, timeout=30) as r:
        raw = r.read().decode("utf-8", errors="replace")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        print("Failed to parse token response.")
        print(raw)
        return 1

    access = data.get("access_token")
    refresh = data.get("refresh_token")
    if not access:
        print("Token response did not include access_token.")
        print(json.dumps(data, indent=2))
        return 1

    print(access)
    if refresh:
        print(f"refresh_token: {refresh}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
