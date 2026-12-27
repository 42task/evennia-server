"""Resolve verified WeChat and Storm Coast devices to the same game identity."""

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
    """Require explicit signed-device claims from the issuer, even for /me."""
    client = http.client.HTTPSConnection("g.4mr.cn", timeout=4)
    try:
        info = _profile(client, "/api/v1/games/storm-coast/me", authorization)
        if (info.get("sessionKind") != "device" or info.get("gameId") != "storm-coast"
                or info.get("signed") is not True or info.get("deviceBound") is not True):
            raise LoginError(403)
        return _subject(info.get("user"))
    finally:
        client.close()
