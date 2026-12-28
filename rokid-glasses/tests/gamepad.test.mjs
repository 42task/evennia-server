import assert from 'node:assert/strict'
import test from 'node:test'
import { createGame } from '../app/gamepad.js'
import { createKeys } from '../app/keys.js'
import { initial, input } from '../app/shared/game.js'

const guest = { phase: 'unbound' }
const sailor = (id, name) => ({ phase: 'bound', user: { id, name } })
const slot = id => 'coast.game.1.' + (id ? 'user.' + id : 'guest')

// Keep the real key recognizer, game controller, story, intent parser and saves
// together. Only the device, network callbacks and clock are simulated.
function cockpit(t, { store = new Map(), restore, write } = {}) {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  let now = 1000
  const frames = [], bindings = [], readings = []
  const last = () => frames.at(-1)
  const current = () => bindings.at(-1)
  const storage = {
    getItem: key => store.get(key) ?? null,
    setItem: write ?? ((key, value) => store.set(key, value)),
  }
  function binding({ onState }) {
    const session = {
      scans: 0, restores: 0, cancellations: 0,
      report: onState,
      restore() {
        this.restores++
        onState({ phase: 'checking' })
        return restore?.(this)
      },
      scan() { this.scans++; onState({ phase: 'scanning' }) },
      cancel() { this.cancellations++; onState(guest) },
      dispose() { this.disposed = true },
    }
    bindings.push(session)
    return session
  }
  const audio = { starts: 0, stops: 0, cancels: 0, playing: false }
  function speech({ onState, onTranscript, onError }) {
    return Object.assign(audio, {
      start() { this.starts++; onState('listen', ''); return true },
      partial(text) { onState('listen', text) },
      stop() { this.stops++; onState('wait', last().heard) },
      result(text) { onState('idle', ''); onTranscript(text) },
      fail(text) { onState('idle', ''); onError(text) },
      cancel() { this.cancels++; onState('idle', '') },
      read(text) { readings.push(text); this.playing = true },
      silence() { this.playing = false },
      dispose() { this.disposed = true },
    })
  }
  const game = createGame({ paint: m => frames.push(m), storage, binding, speech })
  const keys = createKeys(game, () => now)
  function key(code, up = false, repeat = false) {
    let prevented = false, stopped = false
    keys.key({ code, repeat, preventDefault() { prevented = true }, stopPropagation() { stopped = true } }, up)
    assert.equal(prevented, stopped)
    return prevented
  }
  function tap(code = 'Enter') { key(code); key(code, true) }
  function tick(ms) { now += ms; t.mock.timers.tick(ms) }
  function wake(status = guest) { game.show(); current().report(status) }
  function hide() { keys.reset(); game.hide() }
  function select(label) {
    const options = last().options
    const target = options.findIndex(s => s.startsWith(label))
    assert.notEqual(target, -1, label + ' is selectable')
    const n = (target - last().pick + options.length) % options.length
    for (let i = 0; i < n; i++) tap('ArrowDown')
    tap()
  }
  function menu(label) { tap('DoubleTap'); assert.equal(last().panel, 'menu'); select(label) }
  function speak(text) {
    key('Enter'); tick(390); key('Enter', true)
    assert.equal(last().voice, 'wait')
    audio.result(text)
    tick(500)
  }
  t.after(() => { keys.reset(); game.dispose() })
  return { game, last, current, audio, tap, key, tick, wake, hide, select, menu, speak, store, readings, frames, bindings,
    saved: id => JSON.parse(store.get(slot(id)) ?? 'null') }
}

test('raw contacts, short taps, swipes, repeats and menu exit reach the correct recipient', t => {
  const f = cockpit(t)
  f.wake()
  assert.equal(f.key('VolumeUp'), false)
  f.tap('GlobalHook')
  assert.equal(f.last().steps, 0)
  f.key('GlobalHook')
  f.tap('ArrowRight')
  f.key('GlobalHook', true)
  f.tick(500)
  assert.equal(f.audio.starts, 0)
  assert.equal(f.last().pick, 1)
  f.key('Enter')
  f.key('Enter', false, true)
  f.tick(389)
  f.key('Enter', true)
  assert.equal(f.last().title, '海崖木牌')
  assert.equal(f.last().steps, 1)
  f.tap('ArrowLeft')
  assert.equal(f.last().options[f.last().pick], '打开菜单')
  f.tap('Tap')
  assert.equal(f.last().panel, 'menu')
  assert.equal(f.key('Backspace'), false)
  assert.equal(f.key('Backspace', true), false)
  f.select('继续冒险')
  f.tap('ArrowUp')
  f.tap('ArrowDown')
  assert.equal(f.last().pick, 0)
  f.tap('Tap')
  assert.equal(f.last().steps, 2)
})

for (const code of ['GlobalHook', 'Enter']) {
  test(code + ' long press starts once, sends on release and swallows the trailing gesture', t => {
    const f = cockpit(t)
    f.wake()
    f.key(code)
    f.tick(389)
    assert.equal(f.audio.starts, 0)
    f.tick(1)
    f.key(code, false, true)
    f.key('Enter')
    assert.equal(f.audio.starts, 1)
    assert.equal(f.last().voice, 'listen')
    f.audio.partial('请帮我读一读木牌')
    assert.equal(f.last().heard, '请帮我读一读木牌')
    assert.equal(f.saved(), null)
    f.key(code, true)
    assert.equal(f.audio.stops, 1)
    assert.equal(f.last().voice, 'wait')
    assert.equal(f.last().steps, 0)
    f.audio.result('请帮我读一读木牌')
    f.key('Enter', true)
    f.tap('Tap')
    assert.equal(f.last().steps, 1)
    assert.equal(f.last().title, '海崖木牌')
    assert.match(f.last().notice, /读木牌/)
    assert.doesNotMatch(JSON.stringify(f.saved()), /请帮我/)
    f.tick(2301)
    assert.equal(f.last().notice, '')
    f.tap()
    assert.equal(f.last().steps, 2)
  })
}

test('a swipe or back cancels held speech and the delayed Enter cannot spend a turn', t => {
  const f = cockpit(t)
  f.wake()
  for (const code of ['ArrowDown', 'DoubleTap']) {
    f.key('GlobalHook')
    f.tick(400)
    f.tap(code)
    f.key('GlobalHook', true)
    f.tap('Enter')
    assert.equal(f.last().panel, 'play')
    assert.equal(f.last().voice, 'idle')
    assert.equal(f.last().steps, 0)
    assert.equal(f.audio.stops, 0)
    f.tick(500)
  }
  assert.equal(f.audio.starts, 2)
  assert.equal(f.audio.cancels, 2)
})

test('tap-to-talk can send or cancel without holding, including during recognition', t => {
  const f = cockpit(t)
  f.wake()
  f.menu('语音输入')
  assert.equal(f.last().tapTalk, true)
  assert.equal(f.last().voice, 'listen')
  f.tap()
  assert.equal(f.last().voice, 'wait')
  f.tap('DoubleTap')
  assert.equal(f.last().voice, 'idle')
  assert.equal(f.last().steps, 0)
  f.menu('语音输入')
  f.tap('Tap')
  f.audio.result('第三个')
  assert.equal(f.last().title, '老树之巅')
  assert.equal(f.saved().steps, 1)
  f.menu('语音输入')
  f.audio.fail('没听清，请重试')
  assert.match(f.last().notice, /没听清/)
  assert.equal(f.saved().steps, 1)
})

test('ambiguous speech, help and player information never perform an action', t => {
  const f = cockpit(t)
  f.wake()
  f.speak('先读木牌再上桥')
  assert.match(f.last().notice, /一个选项/)
  f.speak('怎么操作')
  assert.equal(f.last().panel, 'help')
  f.tap()
  f.speak('查看玩家信息')
  assert.equal(f.last().panel, 'journal')
  assert.equal(f.last().count, 2)
  f.tap()
  assert.equal(f.last().steps, 0)
  assert.equal(f.saved(), null)
})

test('wake checks once, permits immediate guest play and supports cancellation and six-digit confirmation', t => {
  const f = cockpit(t)
  f.game.show()
  f.game.show()
  assert.equal(f.bindings.length, 1)
  assert.equal(f.current().restores, 1)
  assert.equal(f.last().checking, true)
  assert.equal(f.game.canTalk(), false)
  f.tap()
  assert.equal(f.current().cancellations, 1)
  assert.equal(f.last().checking, false)
  assert.equal(f.last().steps, 0)
  f.tap()
  f.menu('微信绑定')
  f.select('扫描小程序绑定码')
  assert.equal(f.current().scans, 1)
  assert.equal(f.last().account.phase, 'scanning')
  f.current().report({ phase: 'pending', code: '005814' })
  assert.equal(f.last().account.code, '005814')
  assert.match(f.readings.at(-1), /核对绑定码/)
  assert.doesNotMatch(f.readings.join(''), /005814/)
  f.tap()
  assert.equal(f.current().cancellations, 2)
  assert.equal(f.last().panel, 'play')
  f.menu('微信绑定')
  f.select('重新检查绑定')
  assert.equal(f.current().restores, 2)
  f.current().report({ phase: 'pending', code: '000006' })
  f.current().report(sailor('1', '船长'))
  assert.equal(f.last().name, '船长')
  assert.equal(f.last().panel, 'play')
  assert.equal(f.last().steps, 0)
  f.menu('微信账号')
  assert.deepEqual(f.last().options, ['继续冒险'])
  assert.equal(f.saved().steps, 1)
})

test('changing verified identity and losing verification keep all three saves isolated', t => {
  const f = cockpit(t)
  f.wake()
  f.select('读一读木牌')
  f.hide()
  f.wake(sailor('1', '船长'))
  assert.equal(f.last().steps, 0)
  f.select('踏上吊桥')
  f.select('抓紧右侧绳索')
  f.hide()
  f.wake(sailor('2', '水手'))
  assert.equal(f.last().steps, 0)
  f.select('爬上老树')
  f.hide()
  f.game.show()
  assert.equal(f.last().checking, true)
  assert.doesNotMatch(JSON.stringify(f.last()), /水手|老树之巅/)
  f.current().report({ phase: 'error', message: '离线' })
  assert.equal(f.last().title, '海崖木牌')
  assert.equal(f.last().name, '旅人')
  f.hide()
  f.game.show()
  assert.equal(f.last().checking, true)
  f.current().report(sailor('1', '新船长'))
  assert.equal(f.last().title, '吊桥中央')
  assert.equal(f.last().name, '新船长')
  assert.equal(f.saved('2').scene, 'tree')
  assert.equal(f.saved('1').scene, 'wind')
  assert.equal(f.saved().scene, 'sign')
})

test('a new player hears the goal, controls and numbered actions without changing stored settings', t => {
  const f = cockpit(t)
  f.wake()
  assert.match(f.readings[0], /^风暴海崖.*目标.*滑动.*第1项，踏上吊桥.*第3项，爬上老树/)
  assert.equal(f.store.has('coast.reader.1'), false)
  f.speak('关闭自动朗读')
  f.hide()
  const count = f.readings.length
  f.wake()
  assert.equal(f.readings.length, count)
  f.speak('我能做什么')
  assert.match(f.readings.at(-1), /第3项，爬树/)
})

test('one-shot reading leaves preferences untouched and automatic reading follows story and wake', t => {
  const f = cockpit(t, {store:new Map([['coast.reader.1','0']])})
  f.wake()
  assert.equal(f.readings.length, 0)
  f.menu('朗读当前剧情')
  assert.match(f.readings[0], /^风暴海崖/)
  assert.equal(f.last().reader, false)
  f.menu('自动朗读')
  assert.equal(f.last().reader, true)
  assert.equal(f.store.get('coast.reader.1'), '1')
  f.tap()
  assert.match(f.readings.at(-1), /^深渊吊桥/)
  assert.equal(f.audio.playing, true)
  f.hide()
  assert.equal(f.audio.playing, false)
  const count = f.readings.length
  f.wake()
  assert.equal(f.readings.length, count + 1)
  f.menu('自动朗读')
  assert.equal(f.last().reader, false)
  assert.equal(f.store.get('coast.reader.1'), '0')
})

test('journal describes actions in reverse order and restart asks first and retains endings', t => {
  const state = input(input(initial(['escape'], 0), 'ok'), 'ok')
  const f = cockpit(t, { store: new Map([[slot(), JSON.stringify(state)]]) })
  f.wake()
  f.menu('冒险手记')
  assert.equal(f.last().count, 3)
  f.tap('ArrowDown')
  assert.match(f.last().lines.join(''), /携宝归航/)
  f.tap('ArrowDown')
  assert.match(f.last().lines[0], /向前冲/)
  assert.match(f.last().lines[1], /上桥/)
  f.tap()
  f.menu('重新启程')
  assert.equal(f.last().panel, 'confirm')
  f.tap()
  assert.deepEqual(f.saved(), state)
  f.menu('重新启程')
  f.select('确认重新启程')
  assert.equal(f.saved().steps, 0)
  assert.equal(f.saved().hp, 3)
  assert.deepEqual(f.saved().endings, ['escape'])
})

test('broken local storage and account failures leave guest gameplay available', async t => {
  const f = cockpit(t, {
    store: new Map([[slot(), '{bad json']]),
    restore: () => Promise.reject(Error('unavailable')),
    write: () => { throw Error('quota') },
  })
  f.game.show()
  await Promise.resolve()
  assert.equal(f.last().checking, false)
  assert.equal(f.last().account.phase, 'error')
  assert.equal(f.last().title, '风暴海崖')
  f.tap()
  assert.equal(f.last().steps, 1)
  assert.match(f.last().notice, /未保存/)
})

test('hide releases the binding and speech, resets pending holds and ignores late input', t => {
  const f = cockpit(t)
  f.wake()
  f.key('GlobalHook')
  f.hide()
  f.tick(500)
  assert.equal(f.audio.starts, 0)
  assert.equal(f.current().disposed, true)
  f.wake()
  assert.equal(f.bindings.length, 2)
  f.key('GlobalHook')
  f.tick(500)
  assert.equal(f.last().voice, 'listen')
  f.hide()
  const count = f.frames.length
  f.audio.result('上桥')
  f.current().report(sailor('7', '晚到的回调'))
  f.game.press()
  f.tick(5000)
  assert.equal(f.frames.length, count)
  assert.equal(f.store.size, 0)
  f.wake()
  assert.equal(f.last().voice, 'idle')
  assert.equal(f.last().steps, 0)
  f.game.dispose()
  assert.equal(f.audio.disposed, true)
})
