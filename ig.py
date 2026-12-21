"""Pick the right Instagram API for the token in IG_ACCESS_TOKEN.

IGAA... tokens (Instagram login, older apps)   -> graph.instagram.com, IG_USER_ID as given.
EAA...  tokens (Unified / Facebook login, apps created from 2026) -> graph.facebook.com, and the
Instagram business account id is looked up from the token if IG_USER_ID doesn't work there.
"""
import os
import requests

VERSION = os.environ.get("GRAPH_VERSION", "v24.0")
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip().strip("\"'")
GIVEN_USER = os.environ.get("IG_USER_ID", "").strip().strip("\"'")
FACEBOOK = TOKEN.startswith("EAA")
API = f"https://graph.{'facebook' if FACEBOOK else 'instagram'}.com/{VERSION}"


def _get(path, **params):
    params["access_token"] = TOKEN
    r = requests.get(f"{API}/{path}", params=params, timeout=60)
    return r.json() if r.ok else {"error": r.text[:300]}


def resolve_user():
    """Return (ig_user_id, note). note explains what was found, without any secret."""
    if not FACEBOOK:
        return GIVEN_USER or "me", "Instagram-login token"
    if GIVEN_USER:
        d = _get(GIVEN_USER, fields="id,username")
        if "username" in d:
            return d["id"], f"Facebook-login token, IG_USER_ID ok (@{d['username']})"
    d = _get("me/accounts", fields="name,instagram_business_account{id,username}")
    for page in d.get("data", []):
        ig = page.get("instagram_business_account")
        if ig:
            return ig["id"], f"Facebook-login token, found @{ig.get('username')} (id {ig['id']}) via page {page.get('name')}"
    perms = _get("me/permissions")
    granted = [p["permission"] for p in perms.get("data", []) if p.get("status") == "granted"]
    return "", f"Facebook-login token, no Instagram account found. Granted: {', '.join(granted) or perms.get('error', 'none')}"
