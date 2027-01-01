"""Isolated game served under /mud/ by the in-container reverse proxy."""
import os
from django.core.exceptions import ImproperlyConfigured


def _required(name, length=1):
    value = os.environ.get(name, "")
    if len(value) < length:
        raise ImproperlyConfigured(f"Missing or invalid {name}")
    return value


DEBUG = False
SECRET_KEY = _required("EVENNIA_SECRET_KEY", 50)
DATABASES = {
    "default": {
        "ENGINE": "server.conf.mysql",
        "NAME": "evennia",
        "USER": "evennia",
        "PASSWORD": _required("EVENNIA_DB_PASSWORD", 16),
        "HOST": _required("EVENNIA_DB_HOST"),
        "PORT": 3306,
        "OPTIONS": {"charset": "utf8mb4", "connect_timeout": 8},
        "CONN_HEALTH_CHECKS": True,
    }
}
ALLOWED_HOSTS = ["g.4mr.cn", "localhost", "127.0.0.1"]
LOCKDOWN_MODE = True
TELNET_ENABLED = False
WEBSERVER_PORTS = [(4001, 4005)]
WEBSERVER_INTERFACES = ["127.0.0.1"]
WEBSOCKET_CLIENT_INTERFACE = "127.0.0.1"
WEBSOCKET_CLIENT_PORT = 4002
if os.environ.get("WORLD_NODE"):
    WEBSOCKET_PROTOCOL_CLASS = "server.conf.rollout_websocket.GuardedClient"
WEBSOCKET_CLIENT_URL = "wss://g.4mr.cn/mud/ws"
MINI_LOGIN_ENABLED = True
AMP_HOST = AMP_INTERFACE = "127.0.0.1"
UPSTREAM_IPS = ["127.0.0.1"]
STATIC_URL = "/mud/static/"
SESSION_COOKIE_NAME = "mud_sessionid"
CSRF_COOKIE_NAME = "mud_csrftoken"
SESSION_COOKIE_PATH = CSRF_COOKIE_PATH = "/mud/"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
