"""Probe nginx, Evennia's HTTP pair and the WebSocket listener on loopback."""

from http.client import HTTPConnection, HTTPException
from socket import create_connection


def serves(port, path):
    http = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        http.request("HEAD", path)
        return http.getresponse().status == 200
    finally:
        http.close()


def healthy():
    try:
        # Evennia creates a persistent login session for each anonymous page
        # request. These assets exercise nginx and Portal -> Server (4005)
        # without creating thousands of unused database records per day.
        if not serves(8080, "/mud/static/client_zh.js"):
            return False
        if not serves(4001, "/static/webclient/js/evennia.js"):
            return False
        with create_connection(("127.0.0.1", 4002), timeout=1):
            return True
    except (OSError, HTTPException):
        return False


if __name__ == "__main__":
    raise SystemExit(0 if healthy() else 1)
