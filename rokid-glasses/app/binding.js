// Account routes are game-scoped. The unscoped endpoints replace the binding
// of a different game. A QR is a single-use ticket and never a fetch target.
const API = 'https://g.4mr.cn/api/v1/games/storm-coast';
const PENDING = '/bindings/device/pending';
const SLOT = 'storm-coast:binding:v1';
const TICKET = /^https:\/\/g\.4mr\.cn\/bind\?ticket=([a-f0-9]{64})&mode=secure&gameId=storm-coast$/;
const hex = (value, length = 64) => typeof value === 'string' && value.length === length && /^[a-f0-9]+$/.test(value);
const validId = value => typeof value === 'string' && value.length > 0 && value.length <= 255 && !/[\s\p{Cc}\p{Cf}]/u.test(value);
const expires = value => typeof value === 'string' ? Date.parse(value) : NaN;
class BindingError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}
const issue = (hint, status) => new BindingError(hint, status);
const expired = () => issue('二维码已过期，请在小程序刷新', 410);
const offline = () => issue('请检查网络，或先试玩');

function failure(status, code) {
  if (code === 'GAME_NOT_FOUND') return issue('小程序暂未开放风暴海岸绑定', status);
  if (code === 'ROKID_NOT_BOUND') return issue('请扫码确认首次绑定', status);
  if (code === 'PHONE_REQUIRED') return issue('请先在小程序授权手机号', status);
  if (status === 409) return issue('账号冲突，请在小程序核对绑定', status);
  if (status === 410) return expired();
  if (status === 429) return issue('操作频繁，请稍后重试', status);
  if (status >= 500) return issue('账号服务暂不可用，可先试玩', status);
  return issue('绑定未完成，请重新扫码', status);
}

function check(signal) {
  if (signal.aborted) throw issue('已取消');
}

// Native camera and account calls need not honour cancellation. Race a local
// deadline and still clean up any resources returned after the page is gone.
async function limited(signal, ms, timeout, work) {
  check(signal);
  const controller = new AbortController();
  let timer, cancel;
  const interrupted = new Promise((_, reject) => {
    cancel = () => { controller.abort(); reject(issue('已取消')); };
    signal.addEventListener('abort', cancel, { once: true });
    timer = setTimeout(() => { controller.abort(); reject(timeout); }, ms);
  });
  try {
    return await Promise.race([work(controller.signal), interrupted]);
  } finally {
    clearTimeout(timer);
    signal.removeEventListener('abort', cancel);
  }
}

function wait(signal, ms) {
  return new Promise(resolve => {
    function done() {
      clearTimeout(timer);
      signal.removeEventListener('abort', done);
      resolve();
    }
    const timer = setTimeout(done, ms);
    if (signal.aborted) done();
    else signal.addEventListener('abort', done, { once: true });
  });
}

// An existing grant permits a fresh proof. Never open an authorization prompt
// or submit an account ID alone. The one-time code stays in memory.
async function profile(signal, loadOpen) {
  try {
    return await limited(signal, 2500, issue('账号检查超时'), async active => {
      const { createOpenAPI } = await loadOpen();
      check(active);
      const api = await createOpenAPI();
      check(active);
      const auth = await api.auth.checkUserAuth();
      if (active.aborted || auth?.data?.checkResult !== true) return null;
      const { accountId, code } = await api.account.getProfile();
      if (!validId(accountId) || typeof code !== 'string' || !code.trim() || code.length > 1024) return null;
      return { accountId, accountCode: code.trim() };
    });
  } catch { return null; }
}

async function tag(platform, kind, value) {
  const bytes = new TextEncoder().encode(JSON.stringify([SLOT, kind, value]));
  const hash = await platform.crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(hash), n => n.toString(16).padStart(2, '0')).join('');
}

async function camera(platform, signal) {
  const { navigator, ImageCapture, BarcodeDetector } = platform;
  if (!navigator?.mediaDevices?.getUserMedia || !ImageCapture || !BarcodeDetector) {
    throw issue('当前系统不支持扫码，请更新眼镜');
  }
  let stream;
  function stop() {
    const current = stream;
    stream = null;
    current?.getTracks().forEach(track => track.stop());
  }
  signal.addEventListener('abort', stop, { once: true });
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    check(signal);
    const [track] = stream.getVideoTracks();
    const capture = new ImageCapture(track);
    const detector = new BarcodeDetector({ formats: ['qr_code'] });
    async function detect(photo) {
      const frame = photo
        ? await capture.takePhoto({ quality: 'high', mode: 'wide', enableSystemPreview: false })
        : await capture.grabFrame();
      try {
        check(signal);
        const codes = await detector.detect(frame);
        const tickets = codes.map(c => typeof c.rawValue === 'string' && TICKET.exec(c.rawValue)?.[1]).filter(Boolean);
        return new Set(tickets).size === 1 ? tickets[0] : null;
      } finally { frame.close?.(); }
    }
    for (let frame = 1; ; frame++) {
      check(signal);
      const photo = !capture.grabFrame || (capture.takePhoto && frame % 7 === 0);
      let ticket;
      try { ticket = await detect(photo); }
      catch (error) {
        check(signal);
        if (track.readyState === 'ended' || !capture.takePhoto || !capture.grabFrame) throw error;
        if (!photo) ticket = await detect(true);
      }
      if (ticket) return ticket;
      await wait(signal, 280);
    }
  } catch { throw issue('请检查相机权限，重新扫码'); }
  finally {
    signal.removeEventListener('abort', stop);
    stop();
  }
}

function player(data) {
  const user = data?.user;
  if (data?.deviceBound !== true || user?.phoneVerified !== true || !validId(user.id)) return null;
  const name = typeof user.nickname === 'string' ? user.nickname.trim() : '';
  return { id: user.id, name: name || '航海家' };
}

function validClaim(row) {
  return hex(row?.requestId, 32) && hex(row.claimSecret) &&
    typeof row.confirmationCode === 'string' && /^\d{6}$/.test(row.confirmationCode) &&
    Number.isFinite(expires(row.expiresAt));
}

export function createBinding({
  onState, platform = globalThis, loadOpen = () => import('open'),
  now = Date.now, pollMs = 1800, scanMs = 45000,
}) {
  let operation, disposed = false, verified;

  function read() {
    const raw = platform.localStorage?.getItem(SLOT);
    try { return raw ? JSON.parse(raw) : null; } catch { return null; }
  }
  function save(data) {
    try {
      if (data) platform.localStorage.setItem(SLOT, JSON.stringify(data));
      else platform.localStorage?.removeItem(SLOT);
    } catch { throw issue('无法保存绑定，请检查眼镜存储'); }
  }

  async function request(signal, path, body, token) {
    return limited(signal, 8000, offline(), async active => {
      const res = await platform.fetch(API + path, {
        method: body ? 'POST' : 'GET', signal: active, credentials: 'omit',
        redirect: 'error', cache: 'no-store', timeout: 8000,
        headers: { Accept: 'application/json', ...(body ? { 'Content-Type': 'application/json' } : {}),
          ...(token ? { Authorization: 'Bearer ' + token } : {}) },
        ...(body ? { body: JSON.stringify(body) } : {}),
      });
      let data;
      try { data = await res.json(); } catch { /* Classify by status only. */ }
      check(active);
      if (!res.ok) throw failure(res.status, data?.error?.code);
      if (!data) throw issue('账号服务返回异常，请重试');
      return data;
    });
  }

  async function run(scan) {
    if (disposed) return;
    verified = null;
    operation?.abort();
    const own = operation = new AbortController();
    const { signal } = own;
    let agentDeviceId;
    const active = () => {
      check(signal);
      if (platform.navigator?.id !== agentDeviceId) throw issue('设备已切换，请重新打开');
    };
    const show = (phase, message, extra) => {
      active();
      onState({ phase, message, ...extra });
    };
    try {
      agentDeviceId = platform.navigator?.id;
      if (!validId(agentDeviceId)) return show('unbound', '请在眼镜上绑定，或先试玩');
      show(scan ? 'scanning' : 'checking', scan ? '对准风暴海岸绑定码' : '正在检查账号');
      if (!platform.crypto?.subtle || !platform.localStorage) throw issue('请更新眼镜系统后绑定');
      const device = await tag(platform, 'device', agentDeviceId);
      active();
      let row = read();
      if (row && row.device !== device) { save(null); row = null; }

      // Keep only the credential needed by GET /me. Never persist a profile,
      // QR ticket, raw hardware ID, or a signing key for unused write routes.
      function accept(data, account) {
        active();
        const user = player(data);
        if (!user || !hex(data.accessToken) || !hex(data.bindingId, 32) || !hex(data.signingKey) ||
            !(expires(data.expiresAt) > now())) throw issue('绑定信息无效，请重新扫码', 400);
        save({ device, account, userId: user.id, accessToken: data.accessToken, expiresAt: data.expiresAt });
        verified = {id:user.id, device:agentDeviceId, token:data.accessToken};
        show('bound', '微信已绑定', { user });
      }

      if (scan) {
        const ticket = await limited(signal, scanMs, issue('扫码超时，请重试'), s => camera(platform, s));
        active();
        show('checking', '正在申请绑定');
        const result = await request(signal, PENDING, { agentDeviceId, ticket });
        active();
        if (!validClaim(result)) throw issue('绑定申请无效，请刷新二维码');
        if (expires(result.expiresAt) <= now()) throw expired();
        const { requestId, claimSecret, confirmationCode, expiresAt } = result;
        row = { device, requestId, claimSecret, confirmationCode, expiresAt };
        save(row);
      }

      if (validClaim(row)) {
        // A confirmation just before QR expiry starts a fresh two-minute
        // redemption window. Only the service knows whether it was confirmed.
        const deadline = expires(row.expiresAt);
        if (now() < deadline) show('pending', '请在小程序核对六位码', { code: row.confirmationCode });
        while (now() < deadline + 120000) {
          active();
          const data = await request(signal, PENDING + '/' + row.requestId + '/redeem', { claimSecret: row.claimSecret });
          active();
          if (data.status === 'confirmed') return accept(data);
          if (data.status !== 'pending') throw issue('绑定状态异常，请重试');
          if (now() >= deadline) break;
          await wait(signal, pollMs);
        }
        throw expired();
      }

      // A standalone QR session is attached to this device. It does not
      // require a profile or give us permission to link other games.
      const cached = row && hex(row.accessToken) && validId(row.userId) && expires(row.expiresAt) > now();
      const proof = cached && !row.account ? null : await profile(signal, loadOpen);
      active();
      const account = proof && await tag(platform, 'account', proof.accountId);
      active();
      if (cached) {
        if (row.account && !account) throw issue('无法核对当前 Rokid 账号');
        if (row.account && row.account !== account) {
          save(null);
          return show('unbound', '账号已切换，请重新登录');
        }
        const data = await request(signal, '/me', undefined, row.accessToken);
        active();
        const user = player(data);
        if (!user || user.id !== row.userId) throw issue('绑定已变化，请重新扫码', 401);
        verified = {id:user.id, device:agentDeviceId, token:row.accessToken};
        return show('bound', '微信已绑定', { user });
      }
      if (row) save(null);
      if (proof) {
        const data = await request(signal, '/auth/rokid', { agentDeviceId, ...proof });
        active();
        if (data.rokidBound !== true) throw issue('请在小程序确认绑定', 401);
        return accept(data, account);
      }
      show('unbound', '可在微信小程序绑定');
    } catch (error) {
      if (signal.aborted) return;
      const safe = error instanceof BindingError ? error : offline();
      const terminal = [400, 401, 403, 404, 409, 410, 422].includes(safe.status);
      try {
        const row = read();
        if (terminal && (validClaim(row) || (!scan && [401, 403].includes(safe.status)))) save(null);
      } catch { /* Do not surface storage or network exception text. */ }
      onState({ phase: terminal ? 'unbound' : 'error', message: safe.message });
    } finally {
      if (operation === own) operation = null;
    }
  }

  return {
    enter(world, id) {
      if (disposed || !verified || id !== verified.id || platform.navigator?.id !== verified.device) return false;
      world.connect(verified.token);
      return true;
    },
    restore: () => run(false),
    scan: () => run(true),
    cancel() {
      if (disposed) return;
      verified = null;
      operation?.abort();
      try { if (validClaim(read())) save(null); } catch { /* Best effort. */ }
      onState({ phase: 'unbound', message: '已取消绑定' });
    },
    dispose() {
      verified = null;
      disposed = true;
      operation?.abort();
    },
  };
}
