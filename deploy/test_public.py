"""Smoke-test a read-only, network-isolated public server without credentials."""
from http.client import HTTPConnection
import re
import subprocess
import time

server = subprocess.Popen(
    ["nginx", "-c", "/opt/evennia/deploy/webproxy/public.conf", "-g", "daemon off;"]
)


def fetch(path, status=200, method="GET"):
    conn = HTTPConnection("127.0.0.1", 8080, timeout=3)
    try:
        conn.request(method, path, headers={"Host": "g1.4mr.cn"})
        response = conn.getresponse()
        assert response.status == status, (path, response.status)
        assert response.getheader("Set-Cookie") is None
        assert response.getheader("X-Evennia-Web") == "g1.4mr.cn"
        return response.read(), response.headers
    finally:
        conn.close()


try:
    for _ in range(40):
        try:
            page, headers = fetch("/mud/")
            break
        except ConnectionRefusedError:
            time.sleep(0.1)
    else:
        raise RuntimeError("Web container unavailable")
    assert headers.get_content_type() == "text/html"
    assert "wss://g1.4mr.cn" in headers["Content-Security-Policy"]
    assert "风暴海崖" in page.decode()
    assets = re.findall(r'(?:src|href)="(/mud/static/[^"]+)"', page.decode())
    assert len(assets) > 20
    for asset in assets:
        assert fetch(asset)[0] or asset == "/mud/static/webclient/css/custom.css", asset
    for path in ("/mud/ws", "/mud/mini/poll", "/mud/speech/stream", "/mud/version.json", "/admin/"):
        fetch(path, 404)
    fetch("/mud/", 405, "POST")
    print("Standalone client, all linked assets and path isolation OK")
finally:
    server.terminate()
    server.wait(timeout=4)
