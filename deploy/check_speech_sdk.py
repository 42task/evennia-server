"""Exercise the real Linux native binding offline. No RTC connection is made."""
import ctypes
import base64
import json
import os
import ssl

from speech import provider


def check():
    os.environ.update(AGORA_APP_ID="0" * 32, AGORA_APP_CERTIFICATE="1" * 32)
    assert provider.ready()
    assert ssl._create_default_https_context is ssl.create_default_context
    from agora.rtc.agora_base import RTCConnConfig, RtcConnectionPublishConfig
    from agora.rtc.local_user_observer import IRTCLocalUserObserver
    from agora.rtc.rtc_connection_observer import IRTCConnectionObserver
    from agora_key.RtcTokenBuilder2 import Role_Publisher, RtcTokenBuilder

    token = RtcTokenBuilder.build_token_with_uid("0" * 32, "1" * 32, "clip", 123, Role_Publisher, 90, 90)
    assert token.startswith("007")
    from agora_key.convoai_token_builder import ConvoAITokenBuilder

    def sign(channel, uid):
        return ConvoAITokenBuilder.build_token("0"*32, "1"*32, channel, uid, 120, 120)

    task = provider.Task(sign, os.environ)
    assert task.token.startswith("007") and task.token != token
    capture = provider.Capture(task, lambda: False)

    class Events(IRTCConnectionObserver, IRTCLocalUserObserver):
        def on_stream_message(self, user, sender, stream, data, length):
            capture.receive(sender, data)

    service = provider._service
    connection = service.create_rtc_connection(RTCConnConfig(), RtcConnectionPublishConfig())
    observer = Events()
    assert connection.register_observer(observer) == 0
    assert connection.register_local_user_observer(observer) == 0
    data = b"rtc|1|1|" + base64.b64encode(json.dumps({
        "object": "user.transcription", "user_id": int(task.uid), "turn_id": 1,
        "stream_id": 0, "text": "爬树", "final": True,
    }).encode())
    callback = connection.local_user.user_observer_inner.on_stream_message
    callback(None, task.publisher.encode(), 1, ctypes.create_string_buffer(data), len(data))
    assert capture.transcript.final() == "爬树"
    connection.release()
    service.release()


if __name__ == "__main__":
    check()
