import { initial, input, view, valid, weapon, tombs, endings } from './shared/game.js'
import { resolve } from './shared/intent.js'
import { guideRequest, guidance, isAdviceQuestion } from './guidance.js'
import { voiceControl, storyOperations, roomOperations, menuChoice } from './operations.js'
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
  const text=[v.place, ...v.lines].join('。').replace(/。+/g,'。')
  if (s.scene!=='hall') return text
  return text+(s.clue ? '可以说，重听碑文。' : '还没看过方尖碑，推门会失去一颗心。')
}

function pages(s) {
  const facts = [
    ['冒险手记', '生命 '+s.hp+' 颗心，'+weapon(s)+'，已走 '+s.steps+' 步', '收集结局  ' + s.endings.length + ' / 3',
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

export function createGame({paint=()=>{}, storage = globalThis.localStorage, speech = createSpeech, binding = createBinding, portal, sound=createSoundPlayer()}) {
  let world
  let active = false, checking = false, starting = false, bind, user
  let account = guest(), panel = 'play', pos = 0, quickMenu = false
  let notice = '', timer, voice = 'idle', heard = '', tapTalk = false
  let s = load(null), reader = get(READER) !== '0'
  let tip, hinted=false, focusTimer, showCommands=false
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
    onError(message,kind) {
      if (!active) return
      flash(message)
      if (kind!=='tts') audio.read(message)
    },
    onTranscript: submit,
  })

  function readOptions(labels, place, roomCount, commonCount) {
    const text=roomOperations(labels, place, roomCount, commonCount)
    if (!audio.enqueue || text.length<=80) return audio.read(text)
    // Long room menus can exceed the device's 45-second playback timeout.
    // Split only at sentence boundaries so a command and its number stay together.
    const parts=['']
    for (const sentence of text.match(/[^。]+。/g)) {
      const i=parts.length-1
      if (parts[i] && parts[i].length+sentence.length>80) parts.push(sentence)
      else parts[i]+=sentence
    }
    audio.read(parts[0])
    for (const part of parts.slice(1)) audio.enqueue(part)
  }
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
  function cancelFocus() {
    if (focusTimer!=null) clearTimeout(focusTimer)
    focusTimer=undefined
  }
  function clear() { cancelFocus(); if (timer != null) clearTimeout(timer); timer = null; notice = '' }
  function flash(text) {
    if (!active) return
    clear()
    notice = text
    render()
    timer = setTimeout(() => { notice = ''; render() }, 2300)
  }
  function labels() {
    if (panel === 'menu') return ['继续冒险','多人世界','语音输入','冒险手记','自动朗读     ' + (reader ? '开' : '关'), '朗读当前剧情',user ? '微信账号' : '微信绑定','操作帮助','重新启程',
      (music?'关闭':'开启')+'背景音乐',(effects?'关闭':'开启')+'动作音效','听取提示']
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
      if (tip) model.lines=[tip.slice(0,19),tip.slice(19)]
      model.options = v.actions.map(a => showCommands ? a.command : a.title)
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
    tip=undefined
    clear()
    panel = to; pos = index; quickMenu = false; showCommands = false
    render()
    if (panel==='menu' && reader) readOptions(labels())
    if (panel==='confirm') audio.read('重新启程会清除当前单人进度，保留结局。当前选中保留进度。说，确认重新启程，或者，取消。')
    if (panel==='account') {
      if (checking) audio.read('请在微信核对绑定码并确认，轻点可取消。')
      else audio.read((account.message || '微信账号')+'。'+roomOperations(labels()))
    }
    if (panel==='join') audio.read('多人世界。'+(user?'将进入风暴海崖，同一角色会在其他设备下线。':'需要先绑定微信。')+'请说，'+labels()[0]+'，或者，返回。')
  }
  function narrator(before) {
    if (!reader || panel!=='play' || !active || voice!=='idle') return
    const actions = view(s).actions.map((a,i)=>'第'+(i+1)+'项，'+a.title).join('。')
    let result=''
    if (before && before.hp!==s.hp) result=s.hp ? '现在有'+s.hp+'颗心。' : '体力耗尽。'
    if (before && !before.endings.includes(s.scene) && s.endings.includes(s.scene))
      result='新结局，已收集'+s.endings.length+'个，共3个。'
    const intro=s.steps===0 ? '目标是找到古堡神剑。滑动听选项，轻点执行。按住镜腿半秒后，说序号或提示，松开发送。' : ''
    audio.read(story(s).replace(/。?$/,'。')+result+intro+'可选行动。'+actions+'。')
  }
  function journalPage() {
    const entries=pages(s)
    return '第'+(pos+1)+'页，共'+entries.length+'页。'+entries[pos].join('。')+'。'
  }
  function readPanel() {
    if (panel==='journal') return audio.read(journalPage()+'可以说，下一页，或者，返回。')
    audio.read('滑动听选项，轻点执行，双击打开菜单。按住镜腿半秒后说话，松开发送。说，当前目标，提示，我能做什么，或再说一遍。说返回，继续冒险。')
  }
  function focus() {
    if (world) return world.focus()
    if (panel==='journal') return journalPage()
    if (panel==='play' && quickMenu) return '打开菜单。轻点进入。'
    const options=panel==='play' ? view(s).actions.map(a=>showCommands?a.command:a.title) : labels()
    const index=panel==='play' ? s.pick : pos
    return options[index] ? options[index]+'。第'+(index+1)+'项，共'+options.length+'项。' : ''
  }
  function announceFocus() {
    if (!reader || checking) return
    const label=focus()
    if (!label) return
    // Stop the old item now. Rapid swipes only synthesize the final selection.
    audio.silence()
    focusTimer=setTimeout(()=>{
      focusTimer=undefined
      if (active && reader && voice==='idle' && label===focus()) audio.read(label)
    },100)
  }
  function advise(request,question=false) {
    const detailed=request==='hint' && hinted
    hinted=true
    tip=guidance(s,detailed)
    if (question) flash('仅提供提示，未执行行动')
    else render()
    const more=detailed?'':'再说「提示」可以听更具体的线索。'
    audio.read((question?'没有执行行动。':'')+tip+more)
  }
  function narrate(text) {
    if (active && reader && voice==='idle' && world) {
      if (audio.enqueue) audio.enqueue(text)
      else audio.read(text)
    }
  }
  function leave() {
    world?.close()
    world = null
    chatting=false
    follow(s.scene)
    syncSound()
    audio.silence()
    open('play')
    if (active) narrator()
  }
  function join() {
    clear()
    panel = 'world'
    world = createWorld({portal,render,flash,leave,narrate,readOptions,talk:()=>beginTalk(true),
      foley,follow,soundControl,onChat(enabled){chatting=enabled;syncSound()},
      silence:()=>{audio.cancel(); audio.silence()},read:text=>audio.read(text)})
    render()
    if (!bind.enter(world,user.id)) {
      leave()
      flash('请重新验证微信绑定')
      audio.read('请重新验证微信绑定。')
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
      tip=undefined
      hinted=false
      quickMenu = false
      if (panel !== 'account') panel = 'play'
    }
    user = next
    follow(s.scene)
    pos = 0
    if (user) open('play')
    else if (panel==='account') open('account')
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
    tip=undefined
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
    if (a.to==='new') return open('confirm')
    audio.silence()
    const before=s
    s = input({...s,pick:i}, 'ok')
    hinted=false
    follow(s.scene)
    foley.story(before,a,s)
    open('play')
    if (spoken) flash('已执行  ' + a.command)
    save()
    narrator(before)
  }
  function submit(text) {
    if (!active || checking) return
    if (world) return world.submit(text)
    const words=text.trim().replace(/[。！？!?]$/,'').replace(/\s/g,'')
    if ((panel==='play'||panel==='menu') && soundControl(words)) return
    if (panel!=='help' && /^(当前选项|选中了什么|现在选中什么)$/.test(words)) return audio.read(focus())
    if (panel==='menu'||panel==='join'||panel==='confirm') {
      if (/^(取消|返回|返回单人冒险|继续冒险|保留当前进度)$/.test(words)) {open('play');return narrator()}
      if (panel==='confirm') {
        if (words==='确认重新启程') {pos=1;return press()}
        return open('confirm')
      }
      if (panel==='join') {
        if (/^(进入多人世界|前往微信绑定|确认进入)$/.test(words)) {pos=0;return press()}
        return open('join')
      }
      const target=labels().indexOf(menuChoice(words,labels()))
      if (target>=0) {
        if (target===2) {open('play');return audio.read('请按住镜腿说话，松开发送。')}
        pos=target
        return press()
      }
      if (words==='进入多人世界') return open('join')
      if (words==='我的账号') return open('account')
      if (!/^(开启|关闭|打开)自动朗读$/.test(words)) return readOptions(labels())
      open('play')
    }
    if (panel==='journal'||panel==='help') {
      if (/^(取消|返回|继续冒险)$/.test(words)) {open('play'); return narrator()}
      if (panel==='journal' && /^(上一页|下一页)$/.test(words)) move(words==='下一页'?1:-1,false)
      return readPanel()
    }
    if (!['play','account'].includes(panel)) return
    if (/^(开启|打开|关闭)自动朗读$/.test(words)) {
      reader=!words.startsWith('关闭')
      put(READER,reader?'1':'0')
      render()
      return audio.read(reader?'已开启自动朗读。':'已关闭自动朗读。可以说，再说一遍。')
    }
    if (panel==='account') {
      if (/^(取消|返回|继续冒险|返回单人冒险)$/.test(words)) {open('play');return narrator()}
      const target=labels().indexOf(menuChoice(words,labels()))
      if (target>=0) {pos=target;return press()}
      return readOptions(labels())
    }
    if (/^(?:我想|我要|请)?(?:进入|加入|打开)?多人世界$/.test(words)) return open('join')
    if (/^(我的账号|微信账号|微信绑定)$/.test(words)) return open('account')
    if (/^(打开菜单|菜单)$/.test(words)) return open('menu')
    if (/^(重新启程|重新开始|重开)$/.test(words)) return open('confirm')
    const actions = view(s).actions
    if (/^(?:再听|重听|回忆|回想|听听)(?:一下)?(?:方尖碑|碑文|碑上的画像)$/.test(words)) {
      tip=s.clue ? '碑上刻着，'+tombs[s.seal][1] : '还没有读过方尖碑，先到古堡找线索。'
      render()
      return audio.read(tip)
    }
    const request=guideRequest(text)
    if (request) return advise(request)
    if (isAdviceQuestion(text)) return advise('hint',true)
    if (/^(我的状态|当前状态|我还剩几颗心|我还有几颗心|剩余体力|我的装备)$/.test(words))
      return audio.read('你在'+view(s).place+'，生命还有'+s.hp+'颗心，'+weapon(s)+'。已走'+s.steps+'步。')
    const choice=voiceControl(text) || resolve(text, actions)
    if (choice === 'cancel') return
    if (choice === 'scene') return audio.read(story(s))
    if (choice === 'options') {
      showCommands = true
      render()
      return audio.read(storyOperations(view(s)))
    }
    if (choice === 'help' || choice === 'journal') {open(choice); return readPanel()}
    if (typeof choice === 'number') return commit(choice, true)
    flash('请只说一个选项，或说“第二个”')
    audio.read('请只说一个选项，或说，我能做什么。')
  }
  function canTalk() { return active && !checking && (world ? world.canTalk() : ['play','account','journal','help','menu','join','confirm'].includes(panel)) && voice === 'idle' }
  function beginTalk(tap) {
    if (!canTalk()) return
    clear()
    tip=undefined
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
  function move(delta, announce=true) {
    if (!active || voice !== 'idle' || starting) return
    clear()
    if (world) {
      world.move(delta)
      if (announce) announceFocus()
      return
    }
    tip=undefined
    if (panel === 'play') {
      const n = view(s).actions.length
      const cursor = ((quickMenu ? n : s.pick) + n + 1 + delta) % (n+1)
      quickMenu = cursor === n
      if (!quickMenu) s = {...s, pick:cursor}
    } else {
      const n = panel === 'journal' ? pages(s).length : labels().length
      if (!n) return
      pos = (pos + delta + n) % n
    }
    render()
    if (announce) announceFocus()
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
    open(panel === 'menu' ? 'play' : 'menu')
    if (panel==='play') announceFocus()
  }
  function press() {
    if (!active) return
    cancelFocus()
    if (voice !== 'idle') { if (tapTalk) endTalk(); return }
    if (starting) { bind.cancel(); return }
    audio.silence()
    if (world) {clear(); return world.press()}
    if (panel === 'join') {
      if (pos===1) {open('play'); return announceFocus()}
      if (!user) return open('account')
      return join()
    }
    if (panel === 'play') {
      if (quickMenu) return open('menu')
      return commit(s.pick)
    }
    if (panel === 'menu') {
      switch (pos) {
        case 0: open('play'); return announceFocus()
        case 1: return open('join')
        case 2: open('play'); return beginTalk(true)
        case 3: open('journal'); return readPanel()
        case 4:
          reader = !reader
          open('play')
          put(READER,reader?'1':'0')
          return reader ? narrator() : audio.read('已关闭自动朗读。说开启自动朗读可以恢复。')
        case 5: open('play'); return audio.read(story(s))
        case 6: return open('account')
        case 7: open('help'); return readPanel()
        case 8: return open('confirm')
        case 9: return setSound(true,!music)
        case 10: return setSound(false,!effects)
        case 11: open('play'); return advise('hint')
      }
    }
    if (panel === 'confirm') {
      if (pos === 1) { s = initial(s.endings); hinted=false; follow(s.scene); save() }
      open('play')
      return narrator()
    }
    if (panel === 'account') {
      if (user) {open('play');return announceFocus()}
      if (checking) return back()
      if (pos === 0) return bind.scan()
      if (pos === 1) return restore()
      return open('menu')
    }
    open('play')
    announceFocus()
  }

  return { show, hide, move, press, back, beginTalk, endTalk, cancelTalk, canTalk,
    canExit:() => panel === 'menu' && voice === 'idle',
    dispose() { hide(); audio.dispose() } }
}
