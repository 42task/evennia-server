// Keep the stock Evennia emitter and interface. This deployment exposes a
// single WebSocket route, not the built-in site-wide AJAX fallback.
(() => {
    "use strict";
    const endpoint = new URL(document.documentElement.dataset.websocketUrl);
    endpoint.host = location.host;
    endpoint.protocol = location.protocol === "https:" ? "wss:" : "ws:";
    let socket;
    const connection = {
        isOpen: () => socket?.readyState === WebSocket.OPEN,
        connect() {
            if (socket && socket.readyState !== WebSocket.CLOSED) return;
            socket = new WebSocket(endpoint, "v1.evennia.com");
            socket.onopen = () => Evennia.emit("connection_open", ["websocket"], {});
            socket.onclose = () => Evennia.emit("connection_close", ["websocket"], {});
            socket.onmessage = event => Evennia.emit(...JSON.parse(event.data));
        },
        msg(data) {
            if (this.isOpen()) socket.send(JSON.stringify(data));
        },
        close() {
            this.msg(["websocket_close", [], {}]);
            socket?.close();
        },
    };
    Evennia.debug = false;
    Evennia.init({connection});
    $(connection.connect);

    // Keep credentials out of the stock Shift + arrow command history,
    // including partially typed lines saved while scrolling backwards.
    const secret = /^\s*(登录|登陆|注册|创建账号|修改密码|co|con|conn|connect|cr|cre|create|password)(?:\s|$)/i;
    const history = window.plugins.history;
    const {onSend, onKeydown} = history;
    history.onSend = line => secret.test(line) ? null : onSend(line);
    history.onKeydown = event => {
        if (event.shiftKey && [38, 40].includes(event.which) && secret.test(event.target.value)) {
            return true;
        }
        return onKeydown(event);
    };

    // Evennia renders clickable game commands as inline handlers. CSP blocks
    // inline scripts, so accept only the standard single text command as data.
    document.addEventListener("click", event => {
        const link = event.target.closest('a#mxplink[href="#"][onclick]');
        if (!link) return;
        event.preventDefault();
        event.stopPropagation();
        const action = link.getAttribute("onclick");
        const match = /^Evennia\.msg\("text",\[("(?:[^"\\]|\\.)*")\],\{\}\);return false;$/.exec(action);
        if (match) window.plugin_handler.onSend(JSON.parse(match[1]));
    }, true);
})();
