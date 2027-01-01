"""Keep live game sockets on the original world through a planned update."""
from evennia.server.portal.webclient import WebSocketClient
from server.conf.rollout_gate import join


class GuardedClient(WebSocketClient):
    _admission = None

    def onOpen(self):
        self._admission = join()
        if self._admission is None:
            self.sendClose(4001, "Restarting")
            return
        try:
            super().onOpen()
        except BaseException:
            self._admission.close()
            self._admission = None
            raise

    def onClose(self, wasClean, code=None, reason=None):
        if self._admission is None:
            return
        try:
            super().onClose(wasClean, code, reason)
        finally:
            self._admission.close()
            self._admission = None
