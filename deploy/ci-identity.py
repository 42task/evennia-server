"""Disposable HTTPS identity fixture. Never packaged in the game image."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import ssl


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        authorization = self.headers.get("Authorization")
        if self.path == "/api/v1/games/storm-coast/me":
            # Device 1 shares mini player 11. Device 15 is standalone Rokid.
            if authorization == f"Bearer {15:064x}":
                self.respond({
                    "sessionKind": "rokid", "gameId": "storm-coast",
                    "rokidVerified": True, "user": {"id": "rk_" + "a1" * 32},
                })
                return
            for index in range(1, 17):
                if authorization == f"Bearer {index:064x}":
                    self.respond({
                        "sessionKind": "device", "gameId": "storm-coast",
                        "signed": True, "deviceBound": True,
                        "user": {"id": str(10 + index), "phoneVerified": True},
                    })
                    return
            self.send_error(401)
            return
        identities = {"a": ("11", True), "b": ("12", False), "c": ("13", True)}
        for key, (uid, phone) in identities.items():
            if authorization == "Bearer " + key * 64:
                break
        else:
            self.send_error(401)
            return
        if self.path == "/api/v1/me/bindings":
            # 'c' simulates a device token accepted by /me, never by bindings.
            if key == "c":
                self.send_error(401)
                return
            value = {"items": []}
        elif self.path == "/api/v1/me":
            value = {"user": {"id": uid, "phoneVerified": phone}}
        else:
            self.send_error(404)
            return
        self.respond(value)

    def respond(self, value):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())


if __name__ == "__main__":
    server = ThreadingHTTPServer(("", 443), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain("/cert.pem", "/fixture.key")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.serve_forever()
