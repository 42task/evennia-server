"""Resolve verified WeChat and standalone Rokid identities for Storm Coast."""

import http.client
import json
import re

from django.utils.crypto import salted_hmac


class LoginError(Exception):
    def __init__(self, status):
        self.status = status


def _profile(client, endpoint, authorization):
    # HTTPSConnection never follows redirects. Never forward user-controlled URLs,
    # cookies, identifiers or game commands to the account service.
    client.request("GET", endpoint, headers={"Authorization": authorization})
    response = client.getresponse()
    if response.status in (401, 403):
        raise LoginError(401)
    if response.status == 429:
        raise LoginError(429)
    if response.status != 200:
        raise LoginError(503)
    raw = response.read(65537)
    if len(raw) > 65536:
        raise LoginError(503)
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise LoginError(503)
    return data


def _subject(user):
    if not isinstance(user, dict) or user.get("phoneVerified") is not True:
        raise LoginError(403)
    uid = user.get("id")
    if not isinstance(uid, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", uid):
        raise LoginError(503)
    # The issuer enforces a unique (AppID, OpenID) pair for each user ID.
    # Keep this namespace identical for both clients so they share a character.
    return salted_hmac("g.4mr.cn:mini:v1", uid, algorithm="sha256").hexdigest()


def verify_mini(authorization):
    """Called in a worker thread. Return only the stable, namespaced subject."""
    client = http.client.HTTPSConnection("g.4mr.cn", timeout=4)
    try:
        # /me alone accepts device tokens too. /me/bindings is mini-only, and
        # having zero bound devices is valid. Use the SAME bearer for both.
        info = _profile(client, "/api/v1/me/bindings", authorization)
        if not isinstance(info.get("items"), list):
            raise LoginError(503)
        return _subject(_profile(client, "/api/v1/me", authorization).get("user"))
    finally:
        client.close()


def verify_glasses(authorization):
    """Accept only the issuer's game-specific, mutually exclusive session types."""
    client = http.client.HTTPSConnection("g.4mr.cn", timeout=4)
    try:
        info = _profile(client, "/api/v1/games/storm-coast/me", authorization)
        user = info.get("user")
        if info.get("gameId") != "storm-coast" or not isinstance(user, dict):
            raise LoginError(403)
        if info.get("sessionKind") == "rokid":
            # The issuer alone resolves the Rokid proof. A standalone session
            # must not carry any WeChat, phone or device-binding claims.
            if (set(info) != {"gameId", "sessionKind", "rokidVerified", "user"}
                    or info["rokidVerified"] is not True
                    or set(user) != {"id"} or not isinstance(user["id"], str)
                    or not re.fullmatch(r"rk_[0-9a-f]{64}", user["id"])):
                raise LoginError(403)
            return salted_hmac(
                "g.4mr.cn:storm-coast:rokid:v1", user["id"], algorithm="sha256"
            ).hexdigest()
        if (info.get("sessionKind") != "device" or "rokidVerified" in info
                or "rokidVerified" in user
                or info.get("signed") is not True or info.get("deviceBound") is not True):
            raise LoginError(403)
        return _subject(user)
    finally:
        client.close()
