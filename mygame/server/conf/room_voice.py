"""Issue short-lived join credentials for the duplex WHIP gateway.

Port of YodaOS Project's agora-voice-demo/examples/server/token.js.
See WHIP-LICENSE.txt. This gateway expects a JWT distinct from the RTC token.
"""

from base64 import urlsafe_b64encode
import hmac
import json
from os import environ
import re
from time import time


TTL = 120
MAX_UID = 4_294_967_294
_CHANNEL = re.compile(r"sc_[0-9a-f]{32}")
_HEX = re.compile(r"[0-9a-fA-F]{32}")
_ORIGIN = re.compile(r"https://([a-z]{2,4})-webrtc-whip\.\1\.sd-rtn\.com/?")


def valid_channel(value):
    return isinstance(value, str) and _CHANNEL.fullmatch(value) is not None


def _encode(value):
    return urlsafe_b64encode(value).rstrip(b"=")


def _segment(data):
    return _encode(json.dumps(data, separators=(",", ":")).encode("ascii"))


def issue_voice(channel, uid):
    """Sign only server-chosen channels and numeric UIDs. Never call Agora here."""
    if not valid_channel(channel) or type(uid) is not int or not 1 <= uid <= MAX_UID:
        raise ValueError("Invalid voice session")
    # Previously configured projects must opt in before any join or renewal.
    if environ.get("ROKID_VOICE_ROOM") != "1":
        return None
    app_id = environ.get("AGORA_APP_ID", "")
    certificate = environ.get("AGORA_APP_CERTIFICATE", "")
    origin = environ.get("AGORA_WHIP_BASE_URL", "")
    if (not _HEX.fullmatch(app_id) or not _HEX.fullmatch(certificate)
            or app_id.lower() == certificate.lower() or not _ORIGIN.fullmatch(origin)):
        return None

    header = _segment({"alg": "HS256", "typ": "JWT"})
    payload = _segment({
        "version": "1.0", "appID": app_id, "streamID": channel, "uid": str(uid),
        "exp": int(time()) + TTL, "action": "pub", "enableSubAuth": True,
    })
    content = header + b"." + payload
    # The gateway uses the literal ASCII certificate, not hex-decoded bytes.
    signature = hmac.digest(certificate.encode("ascii"), content, "sha256")
    return {
        "channel": channel, "uid": uid, "token": (content + b"." + _encode(signature)).decode("ascii"),
        "baseURL": origin.rstrip("/"), "ttl": TTL,
    }
