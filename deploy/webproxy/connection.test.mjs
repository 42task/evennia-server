import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";
const script = readFileSync(new URL("./connection.js", import.meta.url), "utf8");
function harness(host = "g.4mr.cn", protocol = "https:") {
    const calls = [], events = [], timers = new Map();
    const window = {plugins:{history:{}}, addEventListener(name, cb) { this[name] = cb; }};
    const Evennia = {init({connection}) { this.c = connection; }, emit(...args) { events.push(args); }};
    let counter = 0;
    class WebSocket {
        static OPEN = 1;
        sent = [];
        constructor(url, sub) {
            assert.equal(sub, "v1.evennia.com");
            this.url = url;
            calls.push(this);
        }
        message(cmd="text") {
            this.readyState = 1;
            this.onmessage({data:JSON.stringify([cmd, ["hello"], {}])});
        }
        close() { this.readyState = 3; }
        send(s) { this.sent.push(JSON.parse(s)); }
    }
    vm.runInNewContext(script, {window, Evennia, WebSocket, location:{host, protocol},
        document:{addEventListener() {}}, $:fn=>fn(),
        setTimeout(fn, ms) { timers.set(++counter, {fn, ms}); return counter; },
        clearTimeout(id) { timers.delete(id); },
    });
    function next() {
        const [id, {fn}] = [...timers].sort((a,b)=>a[1].ms-b[1].ms)[0];
        timers.delete(id);
        fn();
    }
    return {calls, events, timers, next, window, c:Evennia.c};
}
test("failed upgrade, silent socket, late event, then direct standby and fresh F round", () => {
    const {calls, events, next, c} = harness();
    calls[0].onerror();
    calls[0].onclose({code:1006});
    c.connect();
    c.msg(["text", ["login"], {}]);
    next();
    calls[1].onmessage({data:"not a packet"});
    next();
    next();
    calls[1].message();
    assert.equal(c.isOpen(), false);
    calls[2].message();
    assert.equal(c.isOpen(), true);
    assert.equal(events.filter(e=>e[0]==="connection_close").length,1);
    assert.deepEqual(calls[2].sent, []);
    calls[2].onclose({code:1006});
    next();
    assert.deepEqual(calls.map(s=>s.url), ["g","g0","g1","g"].map(h=>"wss://"+h+".4mr.cn/mud/ws"));
});
test("heartbeat and intentional close", () => {
    const {calls, events, timers, next, c} = harness();
    calls[0].message();
    next(); next();
    assert.equal(calls[0].sent[0][0], "coast_ping");
    calls[0].message("coast_pong");
    assert.equal(events.length,2);
    next(); next(); next();
    assert.equal(calls.length,2);
    calls[1].message();
    calls[1].onclose({code:1000});
    assert.equal(timers.size,0);
    c.connect();
    c.close();
    assert.equal(timers.size,0);
});
test("local transports never cross hosts and pagehide cancels retries", () => {
    const {calls, next, timers, window} = harness("localhost:8000","http:");
    calls[0].onerror();
    next();
    assert.deepEqual(calls.map(x=>x.url), Array(2).fill("ws://localhost:8000/mud/ws"));
    window.pagehide();
    window.online();
    assert.equal(timers.size,0);
    window.pageshow({persisted:true});
    assert.equal(calls.length,3);
});
