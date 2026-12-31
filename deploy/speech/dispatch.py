"""Submit once to the local Portal. A failed or lost reply must never be replayed."""
import http.client
import json

from speech.text import _COMMON, _WORLD


def submit(ticket, result, cancelled):
    command = result.get("command")
    if not ticket.dispatch or not command:
        return True
    if (ticket.mode != "world" or "query" in result or "narration" in result
            or command not in _COMMON and (command not in _WORLD or command not in ticket.actions)):
        return False
    client = http.client.HTTPConnection("127.0.0.1", 4001, timeout=2)
    try:
        if cancelled():
            return False
        client.request("POST", "/mini/speech-action", json.dumps({"command": command}).encode(), {
            "Content-Type": "application/json", "Authorization": "Bearer " + ticket.dispatch,
        })
        response = client.getresponse()
        if response.status != 200 or json.loads(response.read(256)) != {"ok": True}:
            return False
        result.update(command="", submitted=command)
        return True
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        client.close()
