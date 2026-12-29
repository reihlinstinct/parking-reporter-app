#!/usr/bin/env python3
"""Opt-in city catalog diagnostic. No raw response or exception output."""

import os
import re
import sys
from urllib.error import HTTPError, URLError

from parking_report.api106 import APIError, InputError, Municipality
from parking_report.subjects import catalog_fingerprint, flatten_category_tree

from city_readonly_check import EXPECTED_CATALOG_FINGERPRINT


def city_credentials():
    return {
        "subscription_key": os.environ.get("PARKING_106_SUBSCRIPTION_KEY", ""),
        "login": {
            "UserName": os.environ.get("PARKING_106_USERNAME", ""),
            "Password": os.environ.get("PARKING_106_PASSWORD", ""),
        },
    }


def catalog_request_status(error: Exception) -> str:
    # The pinned helper wraps errors. Inspect types (and HTTP status) only;
    # the exception URL can contain the session token and is never rendered.
    if isinstance(error, InputError):
        return "CATALOG_TOKEN_REJECTED"
    if isinstance(error, APIError):
        error = error.__context__
    if isinstance(error, HTTPError):
        if type(error.code) is int and 300 <= error.code <= 599:
            return f"CATALOG_HTTP_{error.code}"
        return "CATALOG_REQUEST_FAILED"
    if isinstance(error, (URLError, OSError)):
        return "CATALOG_NETWORK_ERROR"
    if isinstance(error, (ValueError, RecursionError)):
        return "CATALOG_INVALID_RESPONSE"
    return "CATALOG_REQUEST_FAILED"


def diagnostic() -> int:
    try:
        client = Municipality(city_credentials())
    except Exception:
        print("CITY_DIAGNOSTIC CREDENTIALS_INVALID")
        return 1
    try:
        token = client.login()
    except Exception:
        print("CITY_DIAGNOSTIC LOGIN_FAILED")
        return 1
    try:
        tree = client.list_subject_categories(token)
    except Exception as error:
        print(f"CITY_DIAGNOSTIC {catalog_request_status(error)}")
        return 1
    try:
        rows = flatten_category_tree(tree)
        digest = catalog_fingerprint(rows)
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or len(rows) > 10000:
            raise ValueError("Invalid diagnostic summary")
    except Exception:
        print("CITY_DIAGNOSTIC CATALOG_INVALID_TREE")
        return 1
    matched = digest == EXPECTED_CATALOG_FINGERPRINT
    code = "MATCH" if matched else "MISMATCH"
    print(f"CITY_DIAGNOSTIC CATALOG_{code} rows={len(rows)} fingerprint={digest}")
    return 0 if matched else 1



if __name__ == "__main__":
    sys.exit(diagnostic())
