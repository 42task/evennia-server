import test from 'node:test';
import assert from 'node:assert/strict';
import { createBinding } from '../app/binding.js';

// All calls, account proofs, camera frames and clocks are local fixtures.
const API = 'https://g.4mr.cn/api/v1/games/storm-coast';
const START = '/bindings/device/pending';
const TICKET = 'a'.repeat(64);
const QR = 'https://g.4mr.cn/bind?ticket=' + TICKET + '&mode=secure&gameId=storm-coast';
const START_TIME = Date.UTC(2026, 11, 20);
const iso = ms => new Date(START_TIME + ms).toISOString();
const claim = {
  requestId: 'b'.repeat(32), claimSecret: 'c'.repeat(64), confirmationCode: '005812',
  expiresAt: iso(10000),
};
const REDEEM = START + '/' + claim.requestId + '/redeem';
const issued = {
  status: 'confirmed', deviceBound: true, accessToken: 'd'.repeat(64), expiresAt: iso(86400000),
  signingKey: 'e'.repeat(64), bindingId: 'f'.repeat(32),
  user: { id: '231', nickname: '守灯人', phoneVerified: true, phoneMasked: 'private-phone' },
};
const ok = body => ({ ok: true, status: 200, json: async () => body });
const fail = (status, code) => ({
  ok: false, status, json: async () => ({ error: { message: 'private-server-text', code } }),
});
function deferred() {
  let resolve;
  const promise = new Promise(r => { resolve = r; });
  return { promise, resolve };
}

function fixture() {
  const states = [], requests = [], replies = [], store = new Map();
  const fx = {
    states, requests, replies, store, time: START_TIME, frames: [[QR]], authorized: false,
    account: 'private-account', profileReads: 0, opened: 0, stopped: 0, closed: 0,
    stream: {
      getTracks: () => [{ stop() { fx.stopped++; } }],
      getVideoTracks: () => [{ readyState: 'live' }],
    },
    platform: {
      crypto: globalThis.crypto,
      localStorage: {
        getItem: key => store.get(key),
        setItem: (key, value) => store.set(key, value),
        removeItem: key => store.delete(key),
      },
      navigator: {
        id: 'fixture-device',
        mediaDevices: {
          async getUserMedia(options) {
            fx.opened++;
            fx.options = options;
            return fx.stream;
          },
        },
      },
      ImageCapture: class {
        async grabFrame() { return { close() { fx.closed++; } }; }
      },
      BarcodeDetector: class {
        async detect() { return fx.frames.shift().map(rawValue => ({ rawValue })); }
      },
      async fetch(url, options) {
        requests.push({ url, ...options });
        const value = replies.shift();
        if (value instanceof Error) throw value;
        return value;
      },
    },
    client(options) {
      return createBinding({
        platform: fx.platform, now: () => fx.time, onState: value => states.push(value),
        pollMs: 1, scanMs: 1000,
        loadOpen: async () => ({
          createOpenAPI: async () => ({
            auth: { checkUserAuth: async () => ({ data: { checkResult: fx.authorized } }) },
            account: { getProfile: async () => {
              fx.profileReads++;
              return { accountId: fx.account, code: 'private-code', phone: 'private-phone' };
            } },
          }),
        }),
        ...options,
      });
    },
    last: () => states.at(-1),
    phases: () => states.map(s => s.phase),
    stored: () => JSON.stringify([...store.values()]),
  };
  return fx;
}

test('no grant or no device never requests a profile, scans or sends identifiers', async () => {
  const f = fixture();
  await f.client().restore();
  assert.equal(f.last().phase, 'unbound');
  f.authorized = true;
  f.platform.navigator.id = 'invalid id';
  await f.client().restore();
  assert.equal(f.last().phase, 'unbound');
  assert.equal(f.profileReads + f.opened + f.requests.length, 0);
});

test('missing fresh proof, unlinked identity or unavailable account service permits manual pairing', async () => {
  const f = fixture();
  f.authorized = true;
  f.account = '';
  await f.client().restore();
  assert.equal(f.requests.length, 0);
  assert.equal(f.last().phase, 'unbound');
  f.account = 'other-account';
  f.replies.push(fail(404, 'ROKID_NOT_BOUND'), fail(503), ok(claim), ok(issued), ok(issued));
  await f.client().restore();
  assert.equal(f.last().phase, 'unbound');
  await f.client().restore();
  assert.equal(f.last().phase, 'error');
  const reads = f.profileReads;
  await f.client().scan();
  await f.client().restore();
  assert.equal(f.last().phase, 'bound');
  assert.equal(f.profileReads, reads);
});

test('authorized account signs in directly and checks a cached session against /me on re-entry', async () => {
  const f = fixture();
  f.authorized = true;
  f.replies.push(ok({ ...issued, rokidBound: true }), ok({ ...issued, user: { ...issued.user, nickname: '新船长' } }));
  await f.client().restore();
  assert.deepEqual(f.phases(), ['checking', 'bound']);
  assert.deepEqual(f.last().user, { id: '231', name: '守灯人' });
  assert.equal(f.requests[0].url, API + '/auth/rokid');
  assert.deepEqual(JSON.parse(f.requests[0].body), {
    agentDeviceId: 'fixture-device', accountId: 'private-account', accountCode: 'private-code',
  });
  assert.doesNotMatch(f.stored(), /private-|fixture-device|nickname|signingKey/);
  await f.client().restore();
  assert.equal(f.last().user.name, '新船长');
  assert.equal(f.requests[1].url, API + '/me');
  assert.equal(f.requests[1].method, 'GET');
  assert.equal(f.requests[1].headers.Authorization, 'Bearer ' + issued.accessToken);
  assert.equal(f.opened, 0);
  f.account = 'other-account';
  await f.client().restore();
  assert.equal(f.last().phase, 'unbound');
  assert.equal(f.store.size, 0);
  assert.equal(f.requests.length, 2);
});

test('secure ticket, six digits including leading zero, pending poll, private credential and re-entry', async () => {
  const f = fixture();
  f.frames = [[
    QR.replace('storm-coast', 'pocket-gb'), QR.split('&gameId')[0], QR.replace('g.4mr.cn', 'example.com'),
    QR + '&ticket=' + TICKET, QR.replace('secure', 'legacy'), QR + '#fragment', QR, QR,
  ]];
  f.replies.push(ok(claim), ok({ status: 'pending' }), ok(issued), ok(issued));
  await f.client().scan();
  assert.deepEqual(f.phases(), ['scanning', 'checking', 'pending', 'bound']);
  assert.equal(f.states[2].code, '005812');
  assert.deepEqual(f.options, { video: true, audio: false });
  assert.equal(f.stopped, 1);
  assert.equal(f.closed, 1);
  assert.deepEqual(f.requests.map(r => r.url), [START, REDEEM, REDEEM].map(path => API + path));
  for (const r of f.requests) {
    assert.equal(r.method, 'POST');
    assert.equal(r.redirect, 'error');
    assert.equal(r.credentials, 'omit');
    assert.equal(r.headers.Authorization, undefined);
  }
  assert.deepEqual(JSON.parse(f.requests[0].body), { agentDeviceId: 'fixture-device', ticket: TICKET });
  assert.deepEqual(JSON.parse(f.requests[1].body), { claimSecret: claim.claimSecret });
  assert.doesNotMatch(JSON.stringify(f.states), /private-|Secret|Token|ticket|device|signingKey/);
  assert.doesNotMatch(f.stored(), /requestId|claimSecret|private-|ticket|fixture-device/);
  await f.client().restore();
  assert.equal(f.last().phase, 'bound');
  assert.equal(f.opened, 1);
});

test('wrong game or multiple candidate tickets cannot start a binding', async () => {
  const f = fixture();
  f.frames = [[QR.replace('storm-coast', 'pocket-gb'), QR.split('&gameId')[0], QR + '&extra=1',
    QR.replace('g.4mr.cn', 'g.4mr.cn.example.com')]];
  await f.client({ scanMs: 40 }).scan();
  f.frames = [[QR, QR.replace(TICKET, '1'.repeat(64))]];
  await f.client({ scanMs: 40 }).scan();
  assert.equal(f.requests.length, 0);
  assert.equal(f.stopped, 2);
  assert.equal(f.closed, 2);
  assert.match(f.last().message, /超时/);
});

test('camera falls back to a high-resolution photo without a system preview', async () => {
  const f = fixture();
  let options;
  f.platform.ImageCapture = class {
    async grabFrame() { throw Error('unsupported'); }
    async takePhoto(value) { options = value; return {}; }
  };
  f.replies.push(fail(404, 'GAME_NOT_FOUND'));
  await f.client().scan();
  assert.equal(options.enableSystemPreview, false);
  assert.match(f.last().message, /暂未开放/);
  assert.equal(f.stopped, 1);
});

test('dispose preserves the pending claim, even when the phone confirms just before expiry', async () => {
  const f = fixture();
  const client = f.client({ onState(s) { f.states.push(s); if (s.phase === 'pending') client.dispose(); } });
  f.replies.push(ok(claim), ok(issued));
  await client.scan();
  assert.match(f.stored(), /claimSecret/);
  assert.doesNotMatch(f.stored(), /ticket|fixture-device/);
  f.time += 11000;
  await f.client().restore();
  assert.equal(f.last().phase, 'bound');
  assert.equal(f.requests.length, 2);
  assert.equal(f.requests[1].url, API + REDEEM);
  assert.equal(f.opened, 1);
});

test('cancel suppresses an in-flight confirmation, clears the claim, and releases late cameras', async () => {
  const f = fixture();
  const late = deferred(), ready = deferred();
  const client = f.client();
  f.replies.push(ok(claim), late.promise);
  const fetcher = f.platform.fetch;
  f.platform.fetch = (url, opts) => { if (url.endsWith('/redeem')) ready.resolve(); return fetcher(url, opts); };
  const running = client.scan();
  await ready.promise;
  client.cancel();
  late.resolve(ok(issued));
  await running;
  assert.equal(f.store.size, 0);
  assert.equal(f.last().phase, 'unbound');
  assert.ok(!f.phases().includes('bound'));
  const permission = deferred(), waiting = deferred();
  f.platform.navigator.mediaDevices.getUserMedia = () => { waiting.resolve(); return permission.promise; };
  const scanning = client.scan();
  await waiting.promise;
  client.cancel();
  permission.resolve(f.stream);
  await scanning;
  assert.equal(f.stopped, 2);
  assert.equal(f.requests.length, 2);
});

test('failed redemption can retry, 410 expires the claim, and no server exception reaches UI', async () => {
  const f = fixture();
  const client = f.client();
  f.replies.push(ok(claim), fail(503), fail(410));
  await client.scan();
  assert.equal(f.last().phase, 'error');
  assert.match(f.stored(), /claimSecret/);
  await client.restore();
  assert.match(f.last().message, /过期/);
  assert.doesNotMatch(JSON.stringify(f.states), /private-/);
  assert.equal(f.store.size, 0);
});

test('a superseded restore cannot clear the fresh account when its late 401 arrives', async () => {
  const f = fixture();
  const client = f.client();
  const late = deferred(), waiting = deferred();
  f.replies.push(ok(claim), ok(issued), late.promise, ok(issued));
  await client.scan();
  const fetcher = f.platform.fetch;
  f.platform.fetch = (url, opts) => { waiting.resolve(); return fetcher(url, opts); };
  const previous = client.restore();
  await waiting.promise;
  await client.restore();
  late.resolve(fail(401));
  await previous;
  assert.equal(f.last().phase, 'bound');
  assert.equal(f.store.size, 1);
  assert.equal(f.requests[2].signal.aborted, true);
});

test('offline is retryable, revoked or mismatched credentials can never restore a player', async () => {
  for (const response of [fail(401), ok({ ...issued, deviceBound: false }),
    ok({ ...issued, user: { ...issued.user, id: '232' } }),
    ok({ ...issued, user: { ...issued.user, phoneVerified: false } })]) {
    const f = fixture();
    f.replies.push(ok(claim), ok(issued), new TypeError('private-code'), response);
    await f.client().scan();
    await f.client().restore();
    assert.equal(f.last().phase, 'error');
    assert.equal(f.last().user, undefined);
    assert.doesNotMatch(f.last().message, /private-/);
    assert.equal(f.store.size, 1);
    await f.client().restore();
    assert.equal(f.last().phase, 'unbound');
    assert.equal(f.store.size, 0);
  }
});

test('invalid code, invalid device session, changed hardware or an expired token cannot log in', async () => {
  for (const start of [{ ...claim, confirmationCode: 123456 }, { ...claim, requestId: '../me' },
    { ...claim, expiresAt: iso(-1) }]) {
    const f = fixture();
    f.replies.push(ok(start));
    await f.client().scan();
    assert.equal(f.requests.length, 1);
    assert.equal(f.store.size, 0);
  }
  const f = fixture();
  f.replies.push(ok(claim), ok({ ...issued, signingKey: null }));
  await f.client().scan();
  assert.equal(f.store.size, 0);
  f.frames.push([QR], [QR]);
  f.replies.push(ok(claim), ok(issued), ok(claim), ok(issued));
  await f.client().scan();
  f.platform.navigator.id = 'different-device';
  await f.client().restore();
  assert.equal(f.last().phase, 'unbound');
  await f.client().scan();
  f.time += 86400001;
  await f.client().restore();
  assert.equal(f.last().phase, 'unbound');
  assert.equal(f.requests.length, 6);
});
