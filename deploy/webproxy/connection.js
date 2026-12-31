// Keep the stock Evennia emitter and interface. Only production may switch
// hosts. A development, preview or local page must stay on its own origin.
(() => {
    "use strict";
    const hosts = ["g.4mr.cn", "g0.4mr.cn", "g1.4mr.cn"];
    const production = location.protocol === "https:" && hosts.includes(location.host);
    const endpoints = production
        ? hosts.map(host => "wss://" + host + "/mud/ws")
        : [(location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/mud/ws"];
    let socket, timer, ready = false, stopped = true, failures = 0, notified = false;
    const clear = () => { clearTimeout(timer); timer = undefined; };
    function retire() {
        clear();
        clearTimeout(heartbeat);
        const old = socket;
        socket = undefined;
        ready = false;
        old?.close();
    }
    function lost(index, normal = false) {
        const established = ready;
        retire();
        if (normal) stopped = true;
        if (!stopped) {
            // An established connection starts a fresh round at F. Failed
            // handshakes advance to the next host without replaying input.
            const next = established ? 0 : (index + 1) % endpoints.length;
            const delay = next ? 150 : Math.min(15000, 750 * 2 ** Math.min(failures++, 5));
            timer = setTimeout(() => dial(next), delay + Math.random() * 250);
        }
        if (!notified || stopped) {
            notified = true;
            Evennia.emit("connection_close", ["websocket"], {retrying: !stopped});
        }
    }
    let heartbeat;
    function watch(ws, index) {
        clearTimeout(heartbeat);
        heartbeat = setTimeout(() => {
            if (socket !== ws) return;
            heartbeat = setTimeout(() => { if (socket === ws) lost(index); }, 12000);
            try { ws.send(JSON.stringify(["coast_ping", [], {}])); }
            catch { lost(index); }
        }, 30000);
    }
    function dial(index) {
        clear();
        if (stopped || socket) return;
        let ws;
        try {
            ws = socket = new WebSocket(endpoints[index], "v1.evennia.com");
        } catch {
            lost(index);
            return;
        }
        // A TLS upgrade alone does not prove that the game is responding.
        timer = setTimeout(() => { if (socket === ws) lost(index); }, 6500);
        ws.onclose = event => {
            if (socket === ws) lost(index, ready && [1000, 1008].includes(event.code));
        };
        ws.onerror = () => { if (socket === ws) lost(index); };
        ws.onmessage = event => {
            if (socket !== ws) return;
            let packet;
            try { packet = JSON.parse(event.data); } catch { return; }
            if (!Array.isArray(packet) || typeof packet[0] !== "string" ||
                !Array.isArray(packet[1]) || !packet[2] || typeof packet[2] !== "object") return;
            if (!ready) {
                ready = true;
                clear();
                // Keep flapping connections from retrying in a tight loop.
                timer = setTimeout(() => { failures = 0; }, 15000);
                notified = false;
                Evennia.emit("connection_open", ["websocket"], {});
            }
            watch(ws, index);
            if (packet[0] !== "coast_pong") Evennia.emit(...packet);
        };
    }
    const connection = {
        isOpen: () => ready && socket?.readyState === WebSocket.OPEN,
        isRetrying: () => !stopped && !ready,
        connect() {
            if (socket || timer !== undefined) return;
            stopped = false;
            notified = false;
            failures = 0;
            dial(0);
        },
        msg(data) {
            if (this.isOpen()) socket.send(JSON.stringify(data));
        },
        close() {
            stopped = true;
            this.msg(["websocket_close", [], {}]);
            retire();
        },
    };
    window.addEventListener("online", () => {
        if (!stopped && !socket) dial(0);
    });
    let resume = false;
    window.addEventListener("pagehide", () => {
        resume = !stopped;
        stopped = true;
        retire();
    });
    window.addEventListener("pageshow", event => {
        if (event.persisted && resume) connection.connect();
    });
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
