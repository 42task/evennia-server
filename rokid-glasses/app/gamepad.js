import { initial, input, view, valid, weapon, tombs, endings } from './shared/game.js'
import { resolve } from './shared/intent.js'
import { createSpeech } from './voice.js'
import { createBinding } from './binding.js'
import { createWorld } from './world.js'
import { createSoundPlayer } from './sound-player.js'
import { createScore } from './score.js'
import { createFoley } from './foley.js'

const READER = 'coast.reader.1'
const MUSIC = 'coast.music.1', EFFECTS = 'coast.effects.1'
const slots = id => 'coast.game.1.' + (id ? 'user.' + id : 'guest')
const busy = a => ['scanning','checking','pending'].includes(a.phase)
const guest = () => ({ phase:'unbound', message:'可在微信小程序绑定' })
const story = s => {
  const v = view(s)
  return [v.place, ...v.lines].join('。').replace(/。+/g,'。')
}

function pages(s) {
  const facts = [
    ['冒险手记', '已走 ' + s.steps + ' 步    武器  ' + weapon(s), '收集结局  ' + s.endings.length + ' / 3',
      s.clue ? '碑上的画像' : '尚未找到方尖碑', s.clue ? tombs[s.seal][1] : '去古堡寻找神剑的下落。',
      s.told ? '誓言  我来换你守夜' : s.sign ? '木牌  神兵长眠墓中' : '留意路旁的线索。'],
    ['结局图鉴', ...Object.keys(endings).map((key,i) => '0' + (i+1) + '    ' + (s.endings.includes(key) ? endings[key] : '尚未解锁'))]
  ]
  for (let i = s.log.length; i > 0; i -= 4) {
    const lines = s.log.slice(Math.max(i-4,0),i).reverse()
      .map((e,j) => (s.steps-s.log.length+i-j) + '   ' + e.from + '  ·  ' + e.cmd)
    facts.push(['最近行动', ...lines])
  }
  return facts
}

export function createGame({paint, storage = globalThis.localStorage, speech = createSpeech, binding = createBinding, portal, sound=createSoundPlayer()}) {
  let world
  let active = false, checking = false, starting = false, bind, user
  let account = guest(), panel = 'play', pos = 0, quickMenu = false
  let notice = '', timer, voice = 'idle', heard = '', tapTalk = false
  let s = load(null), reader = get(READER) === '1'
  let music = get(MUSIC)!=='0', effects = get(EFFECTS)!=='0', chatting=false
  const score=createScore(sound)
  const foley=createFoley(name=>{if (active && effects) sound.effect(name)})
  function follow(scene) {
    if (active) score.follow(music ? scene : null)
  }
  function syncSound() {
    if (active) sound.pause(voice!=='idle' || chatting)
  }
  function setSound(isMusic,enabled) {
    if (isMusic) {
      music=enabled
      follow(world ? world.place() : s.scene)
    } else {
      effects=enabled
      if (!enabled) sound.effect('')
    }
    if (!world && panel==='menu') open('play')
    put(isMusic ? MUSIC : EFFECTS,enabled?'1':'0')
    const message=(enabled?'已开启':'已关闭')+(isMusic?'背景音乐':'动作音效')
    flash(message)
    audio.read(message+'。')
  }
  function soundControl(words) {
    const match=words.match(/^(开启|打开|关闭)((?:背景)?音乐|(?:动作)?音效)$/)
    if (!match) return false
    setSound(match[2].endsWith('音乐'),match[1]!=='关闭')
    return true
  }
  const audio = speech({
    onSpeaking:sound.speaking,
    onState(phase, text) { voice = phase; heard = text; syncSound(); render() },
    onError: flash, onTranscript: submit,
  })

  function get(key) {
    try { return storage?.getItem(key) } catch { return null }
  }
  function put(key, value) {
    try { storage.setItem(key, value) } catch { flash('存储不可用，本次进度未保存') }
  }
  function load(id) {
    try {
      const saved = JSON.parse(get(slots(id)))
      if (valid(saved)) return saved
    } catch { /* Keep an unreadable save intact until the next action. */ }
    return initial()
  }
  function save() { put(slots(user?.id), JSON.stringify(s)) }
  function clear() { if (timer != null) clearTimeout(timer); timer = null; notice = '' }
  function flash(text) {
    if (!active) return
    clear()
    notice = text
    render()
    timer = setTimeout(() => { notice = ''; render() }, 2300)
  }
  function labels() {
    if (panel === 'menu') return ['继续冒险','多人世界','语音输入','冒险手记','自动朗读     ' + (reader ? '开' : '关'), '朗读当前剧情',user ? '微信账号' : '微信绑定','操作帮助','重新启程',
      (music?'关闭':'开启')+'背景音乐',(effects?'关闭':'开启')+'动作音效']
    if (panel === 'join') return [user ? '进入多人世界' : '前往微信绑定','返回单人冒险']
    if (panel === 'confirm') return ['保留当前进度','确认重新启程']
    if (panel === 'account') return user ? ['继续冒险'] : busy(account) ? ['取消并返回'] : ['扫描小程序绑定码','重新检查绑定','返回菜单']
    return []
  }
  function render() {
    if (!active) return
    if (starting) {
      paint({ panel:'play', checking:true, name:'旅人' })
      return
    }
    if (world) {
      paint({panel:'world',online:world.model(),voice,heard,tapTalk,notice})
      return
    }
    const v = view(s)
    const model = { panel, pos, reader, name:user?.name || (user ? '冒险者' : '旅人'), hp:s.hp, weapon:weapon(s),
      steps:s.steps, notice, voice, heard, tapTalk, account, checking, title:v.place, art:v.art, lines:v.lines,
      options:labels(), pick:pos }
    if (panel === 'play') {
      model.options = v.actions.map(a => a.title)
      model.pick = quickMenu ? model.options.length : s.pick
      if (quickMenu) model.options.push('打开菜单')
    } else if (panel === 'journal') {
      const entries = pages(s)
      const [title,...lines] = entries[pos]
      Object.assign(model, { title, lines, count:entries.length })
    }
    paint(model)
  }
  function open(to, index = 0) {
    clear()
    panel = to; pos = index; quickMenu = false
    render()
  }
  function narrator() { if (reader && panel === 'play') audio.read(story(s)) }
  function leave() {
    world?.close()
    world = null
    chatting=false
    follow(s.scene)
    syncSound()
    audio.silence()
    open('play')
  }
  function join() {
    clear()
    panel = 'world'
    world = createWorld({portal,render,flash,leave,talk:()=>beginTalk(true),
      foley,follow,soundControl,onChat(enabled){chatting=enabled;syncSound()},
      silence:()=>{audio.cancel(); audio.silence()},read:text=>audio.read(text)})
    render()
    if (!bind.enter(world,user.id)) {
      leave()
      flash('请重新验证微信绑定')
    }
  }
  function update(a) {
    if (!active) return
    const wasStarting = starting
    account = a
    checking = busy(a)
    if (checking) {
      if (a.phase === 'pending') { starting = false; open('account') }
      else { pos = 0; render() }
      return
    }
    starting = false
    const next = a.phase === 'bound' ? a.user : undefined
    if (user?.id !== next?.id) {
      audio.cancel(); audio.silence()
      s = load(next?.id)
      quickMenu = false
      if (panel !== 'account') panel = 'play'
    }
    user = next
    follow(s.scene)
    pos = 0
    if (user) open('play')
    else render()
    if (wasStarting || user) narrator()
  }
  function restore() {
    const current = bind
    try {
      current.restore()?.catch?.(() => {
        if (current === bind) update({phase:'error', message:'账号服务暂时不可用'})
      })
    } catch { update({phase:'error',message:'账号服务暂时不可用'}) }
  }
  function show() {
    if (active) { render(); return }
    active = true
    starting = checking = true
    account = {phase:'checking',message:'正在检查账号'}
    bind = binding({onState:update})
    render()
    restore()
  }
  function hide() {
    active = false
    score.close()
    if (world) leave()
    clear()
    bind?.dispose()
    bind = null
    audio.cancel(); audio.silence()
    voice = 'idle'; heard = ''; tapTalk = false
    if (panel === 'account') panel = 'play'
  }
  function commit(i, spoken) {
    const a = view(s).actions[i]
    if (!a) return
    audio.silence()
    const before=s
    s = input({...s,pick:i}, 'ok')
    follow(s.scene)
    foley.story(before,a,s)
    open('play')
    if (spoken) flash('已执行  ' + a.command)
    save()
    narrator()
  }
  function submit(text) {
    if (active && world) return world.submit(text)
    if (!active || panel !== 'play' || checking) return
    if (soundControl(text.trim().replace(/[。！？!?]$/,'').replace(/\s/g,''))) return
    const choice = resolve(text, view(s).actions)
    if (choice === 'help' || choice === 'journal') return open(choice)
    if (typeof choice === 'number') commit(choice, true)
    else flash('请只说一个选项，或说“第二个”')
  }
  function canTalk() { return active && !checking && (world ? world.canTalk() : panel === 'play') && voice === 'idle' }
  function beginTalk(tap) {
    if (!canTalk()) return
    clear()
    quickMenu = false
    tapTalk = tap
    if (world) {
      audio.silence()
      if (world.pushRadio()) return
      world.mute()
    }
    world?.begin()
    audio.start()
  }
  function endTalk() { world?.mute(); if (voice === 'listen') audio.stop() }
  function cancelTalk() { world?.mute(); audio.cancel() }
  function move(delta) {
    if (!active || voice !== 'idle' || starting) return
    clear()
    if (world) return world.move(delta)
    if (panel === 'play') {
      const n = view(s).actions.length
      const cursor = ((quickMenu ? n : s.pick) + n + 1 + delta) % (n+1)
      quickMenu = cursor === n
      if (!quickMenu) s = {...s, pick:cursor}
    } else {
      const n = panel === 'journal' ? pages(s).length : labels().length
      if (n) pos = (pos + delta + n) % n
    }
    render()
  }
  function back() {
    if (!active) return
    if (voice !== 'idle') return cancelTalk()
    audio.silence()
    if (world) {clear(); return world.back()}
    if (starting || (panel === 'account' && checking)) {
      bind.cancel()
      return open('play')
    }
    open(panel === 'play' ? 'menu' : panel === 'menu' ? 'play' : 'menu')
  }
  function press() {
    if (!active) return
    if (voice !== 'idle') { if (tapTalk) endTalk(); return }
    if (starting) { bind.cancel(); return }
    audio.silence()
    if (world) {clear(); return world.press()}
    if (panel === 'join') {
      if (pos===1) return open('play')
      if (!user) return open('account')
      return join()
    }
    if (panel === 'play') {
      if (quickMenu) return open('menu')
      return commit(s.pick)
    }
    if (panel === 'menu') {
      switch (pos) {
        case 0: return open('play')
        case 1: return open('join')
        case 2: open('play'); return beginTalk(true)
        case 3: return open('journal')
        case 4: reader = !reader; open('play'); put(READER,reader?'1':'0'); return narrator()
        case 5: open('play'); return audio.read(story(s))
        case 6: return open('account')
        case 7: return open('help')
        case 8: return open('confirm')
        case 9: return setSound(true,!music)
        case 10: return setSound(false,!effects)
      }
    }
    if (panel === 'confirm') {
      if (pos === 1) { s = initial(s.endings); follow(s.scene); save() }
      open('play')
      return narrator()
    }
    if (panel === 'account') {
      if (user) return open('play')
      if (checking) return back()
      if (pos === 0) return bind.scan()
      if (pos === 1) return restore()
      return open('menu')
    }
    open('play')
  }

  return { show, hide, move, press, back, beginTalk, endTalk, cancelTalk, canTalk,
    canExit:() => panel === 'menu' && voice === 'idle',
    dispose() { hide(); audio.dispose() } }
}
