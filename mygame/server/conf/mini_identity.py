"""Resolve verified platform identities and isolated device guests."""

import http.client
import json
import re
import secrets
import unicodedata

from django.utils.crypto import salted_hmac


class LoginError(Exception):
    def __init__(self, status):
        self.status = status


def device_digest(device):
    """Match the glasses' navigator.id validation. This is not proof of identity."""
    if (not isinstance(device, str) or not 1 <= len(device) <= 255
            or any(c.isspace() or unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in device)
            or len(device.encode("utf-16-le")) > 510):
        raise LoginError(400)
    return salted_hmac("g.4mr.cn:storm-coast:hardware:v1", device, algorithm="sha256").hexdigest()


def guest_identity(device, authorization):
    """A fresh install gets a new save even if someone else claimed this ID."""
    if authorization is None:
        nonce = secrets.token_hex(16)
    else:
        if not re.fullmatch(r"Bearer [0-9a-f]{64}", authorization):
            raise LoginError(401)
        nonce = authorization[7:39]
    tag = salted_hmac("g.4mr.cn:storm-coast:guest-token:v1", device + ":" + nonce,
                      algorithm="sha256").hexdigest()[:32]
    token = nonce + tag
    if authorization is not None and not secrets.compare_digest(authorization[7:], token):
        raise LoginError(401)
    subject = salted_hmac("g.4mr.cn:storm-coast:guest:v1", device + ":" + token,
                          algorithm="sha256").hexdigest()
    return subject, token


def _profile(client, endpoint, authorization):
    # HTTPSConnection never follows redirects. Never forward user-controlled URLs,
    # cookies, identifiers or game commands to the account service.
    client.request("GET", endpoint, headers={"Authorization": authorization})
    response = client.getresponse()
    if response.status in (401, 403):
        raise LoginError(401)
    if response.status == 429:
        raise LoginError(429)
    if response.status in (408, 500, 502, 503, 504):
        raise _Unavailable()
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


class _Unavailable(Exception):
    """Only a temporary issuer failure allows a read from the next host."""


def _lookup(read):
    # Only GETs to the three fixed Maya identities. Never follow a redirect,
    # retry an authentication failure or combine replies from different hosts.
    for host in ("g.4mr.cn", "g0.4mr.cn", "g1.4mr.cn"):
        client = http.client.HTTPSConnection(host, timeout=4)
        try:
            return read(client)
        except (_Unavailable, OSError, http.client.HTTPException):
            continue
        finally:
            client.close()
    raise LoginError(503)


def verify_mini(authorization):
    """Called in a worker thread. Return only the stable, namespaced subject."""
    def read(client):
        # /me alone accepts device tokens too. /me/bindings is mini-only, and
        # having zero bound devices is valid. Use the SAME bearer for both.
        info = _profile(client, "/api/v1/me/bindings", authorization)
        if not isinstance(info.get("items"), list):
            raise LoginError(503)
        return _subject(_profile(client, "/api/v1/me", authorization).get("user"))

    return _lookup(read)


def verify_glasses(authorization, *, with_kind=False):
    """Accept only the issuer's game-specific, mutually exclusive session types."""
    def read(client):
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
            subject = salted_hmac(
                "g.4mr.cn:storm-coast:rokid:v1", user["id"], algorithm="sha256"
            ).hexdigest()
        else:
            if (info.get("sessionKind") != "device" or "rokidVerified" in info
                    or "rokidVerified" in user
                    or info.get("signed") is not True or info.get("deviceBound") is not True):
                raise LoginError(403)
            subject = _subject(user)
        return (info["sessionKind"], subject) if with_kind else subject

    return _lookup(read)
