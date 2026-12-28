import {createPortal} from './portal.js'
import {menuChoice,voiceControl} from './operations.js'
import {guideRequest,isAdviceQuestion} from './guidance.js'
import {createChat} from './chat.js'

const aliases = {
  爬树:'上树 老树 爬上 大树 树顶', 北边小路:'向北 北边 往北 走北 北 去客栈',
  进店:'进门 进去 走进客栈 进客栈', 出店:'出门 离开客栈 出去', 取武器:'拿剑 取剑 拿武器 拔剑',
  返回海崖:'回海崖 向南 南边', 踏上吊桥:'过桥 上桥 去吊桥', '读 木牌':'读牌 木牌 看牌',
  '看 方尖碑':'石碑 碑文 方尖碑', 走下石阶:'下楼 下去 向下', 走上石阶:'上楼 上去',
  东:'往东 向东 东边', 西:'往西 向西 西边', '攻击 幽灵':'攻击幽灵 打幽灵', 格挡:'防御 挡住',
  '掌柜 古堡怎么走':'问掌柜 打听古堡', 状态:'查看状态 我的状态 血量', 在线:'谁在线', 背包:'行囊 查看背包 打开背包',
  同房旅人:'这里有谁 附近有谁 同房玩家 看看周围的人', 查看消息:'消息 查看记录', 多人菜单:'怎么玩 游戏说明 玩法',
  '劈砍 幽灵':'劈砍 攻击幽灵 打幽灵', '刺击 幽灵':'刺击 刺幽灵', '对话':'问掌柜 打听古堡'
}

// Match complete phrases only. A substring match on 看 can cause a fall.
function worldChoice(text,labels) {
  const selected=menuChoice(text,labels)
  if (selected) return selected
  const request=text.replace(/[\s，。？！、,.!?]/g,'').replace(/^(请帮我|我想要|我想|我要|帮我|请)/,'')
  const matches=labels.filter(label=>typeof aliases[label]==='string' && aliases[label].split(' ').includes(request))
  if (matches.length===1) return matches[0]
}

const social = ['同房旅人','声网语音房','房间发言','查看消息','语音输入','朗读消息','离开多人世界']
const common = ['看','背包','状态','在线']
const controls = ['同房旅人','房间发言','查看消息','多人菜单']
const take = (text,n=20) => {
  const chars = Array.from(text), result = []
  for (let i=0; i<chars.length; i+=n) result.push(chars.slice(i,i+n).join(''))
  return result
}
const plain = text => text.replace(/[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]+/g,' ').replace(/\s+/g,' ').trim()
const changed = (a,b) => a.place!==b.place || a.voiceRoom!==b.voiceRoom || JSON.stringify(a.actions)!==JSON.stringify(b.actions)
const stationary = ['读 木牌','看 古井','看 武器桶','看 掌柜','看 石棺','看 方尖碑','取武器','对话','爬树','摸索','格挡','看 墙']

// Presence and the action menu only change on a server room packet. Messages
// (including other people's speech) are never interpreted as commands.
export function createWorld({portal=createPortal,render,flash,leave,talk,silence,read,narrate,readOptions,
  foley, follow, onChat, soundControl}) {
  let room, mode='joining', pick=0, message='', draft='', pages=[], title='', failure=''
  let closed=false, busy=false, revision=0, speaking, updated=false
  const history=[]
  let pending='', timer
  function clearNarration() {
    if (timer!=null) clearTimeout(timer)
    timer=undefined
    pending=''
  }
  // Group messages from one poll so fragments don't interrupt each other.
  function tell(text) {
    if (!narrate || mode!=='room' || chat.state().transmitting) return
    pending=(pending ? pending+'。'+text : text).slice(-300)
    if (timer!=null) return
    timer=setTimeout(()=>{
      const line=pending
      clearNarration()
      if (!closed && mode==='room' && !chat.state().transmitting) narrate(line)
    },120)
  }
  function note(text) {
    if (closed) return
    const value=plain(text)
    if (!value) return
    message=value.slice(0,2048)
    history.unshift(message)
    if (history.length>18) history.pop()
    if (mode==='pages') updated=true
    tell(message.slice(0,180))
    render()
  }
  function show(next,selection=0) {
    if (next!=='room') clearNarration()
    if (mode!==next) revision++
    mode=next
    pick=selection
    updated=false
    if (mode!=='confirm') draft=''
    render()
  }
  function snapshot(r) {
    if (closed) return
    const prior = room
    room = r
    chat.setRoom(r.players===null?null:r.voiceRoom)
    if (prior?.place!==r.place) follow?.(r.place)
    foley?.room(prior,r)
    if (!prior || changed(prior,r)) {
      revision++
      if (prior && prior.place!==r.place) {message='';clearNarration()}
      const discarded=mode==='confirm'||mode==='say'
      if (mode==='joining' || mode==='room' || discarded) show('room')
      if (prior && mode==='room') flash('地点或行动已更新')
      if (discarded) read('地点或行动已变化，发言已取消。')
      else if (prior && prior.place!==r.place) tell('已到达'+r.place)
    }
    if (prior && prior.place===r.place && prior.players && r.players) {
      const arrived = r.players.filter(x=>!prior.players.includes(x))
      const gone = prior.players.filter(x=>!r.players.includes(x))
      if (arrived.length || gone.length) note([arrived.length && arrived.join('、')+' 来了',gone.length && gone.join('、')+' 离开了'].filter(Boolean).join('。'))
    }
    if (!prior) {
      const nearby=r.players===null ? '这里看不清其他旅人' :
        r.players.length ? '同房还有'+r.players.length+'位旅人' : '这里暂时只有你'
      read('已进入多人世界。'+r.name+'，你在'+r.place+'。'+nearby+'。'+focus()+'可以说，这里有谁，或，我能做什么。')
    }
    render()
  }
  const link = portal({onRoom:snapshot,onText:note,onError:text=>{
    if (closed) return
    speaking=undefined
    clearNarration()
    chat.close()
    silence()
    failure=text; room=null; message=draft=''; pages=[]; history.length=0
    follow?.(null)
    show('error')
    read(text+'。可以说，返回单人冒险。')
  },onNotice:text=>{
    if (closed) return
    flash(text)
    if (!chat.state().transmitting) read(text)
  }})
  let chatPhase='off'
  const chat=createChat({ticket:key=>link.ticket(key),notify(){
    if (closed) return
    const {enabled,transmitting,phase,reason}=chat.state()
    const previous=chatPhase
    chatPhase=phase
    onChat?.(enabled)
    render()
    if (mode!=='chat' || transmitting) return
    if (phase==='joining') return read('正在连接语音房，请稍候。')
    if (phase==='ready') {
      if (previous==='ready') return read('已闭麦。')
      read('已加入语音房，当前闭麦。此页长按会向同房旅人公开说话，松开闭麦。当前选中'+focus())
    } else if (reason) read(reason+'。'+focus())
  }})

  // Give the HUD and spoken ordinals the same order. Keep destructive
  // exits touch-only. Public speech must always use the draft preview.
  function voiceMenu() {
    const actions=room.actions.filter(a=>!common.includes(a) && !controls.includes(a) &&
      !/^(重新开始|离开教学|返回大厅|结束旅程|说(?:\s|$))/.test(a))
    const local=Array.from(new Set(actions))
    return {labels:[...local,...common,...controls],roomActionCount:local.length}
  }
  function list() {
    if (mode==='chat') return chat.state().enabled ? ['返回房间，继续收听','退出语音房'] : ['加入语音房','返回房间']
    if (mode==='room') return Array.from(new Set([...voiceMenu().labels,...room.actions.filter(a=>!/^说(?:\s|$)/.test(a))]))
    if (mode==='social') return social
    if (mode==='confirm') return ['确认发言','取消']
    if (mode==='say') return ['说一句话','大家好！','一起去古堡吗？','请等我一下。','返回']
    if (mode==='error') return ['返回单人冒险']
    return []
  }
  function describeOptions() {
    if (mode==='error') return read('连接已断开。可以说，返回单人冒险。')
    if (!room) return
    if (mode==='room') {
      const {labels,roomActionCount}=voiceMenu()
      return readOptions(labels,room.place,roomActionCount,common.length)
    }
    if (mode==='social') return readOptions(list())
    const here='你在'+room.place+'。'
    if (mode==='say') return read(here+'正在准备房间发言。可以说出内容，核对后再发送，或者说，取消。')
    if (mode==='confirm') return read(here+'发言尚未发送。可以说，确认发言，或者，取消。')
    if (mode==='people'||mode==='pages') {
      const more=mode==='people' ? room.players?.length>5 : pages.length>1
      const paging=more ? '上一页，下一页，或者，' : ''
      return read(here+'可以说，'+paging+'返回。')
    }
  }
  function model() {
    const people = room?.players
    const count = people ? people.length + ' 人' : '不可见'
    const lines = take(message || '正在等待房间消息…')
    if (lines.length>2) lines[1]=Array.from(lines[1]).slice(0,19).join('')+'…'
    if (mode==='confirm') return {mode,title:'发到当前房间？',lines:take(draft),options:list(),pick}
    if (mode==='pages') return {mode,title,lines:pages[pick],pick,count:pages.length,updated}
    if (mode==='people') {
      const names=people===null ? ['这里看不清其他旅人'] : people.length ? people : ['这里暂时只有你']
      const n=Math.ceil(names.length/5)
      pick=Math.min(pick,n-1)
      return {mode,title:'同房旅人  '+count,lines:names.slice(pick*5,pick*5+5),pick,count:n}
    }
    return {mode,room,pick,title:room?.place,options:list(),lines:lines.slice(0,2),count,busy,failure,chat:chat.state()}
  }
  // A swipe only describes the current control or page. Never infer an
  // action from a message, a draft or a player's name.
  function focus() {
    if (closed || chat.state().transmitting) return ''
    if (mode==='joining') return '正在进入多人世界。双击返回单人冒险。'
    if (mode==='error') return '连接已断开。轻点返回单人冒险。'
    if (mode==='people' || mode==='pages') {
      const page=model()
      const heading=mode==='people' ? '同房旅人' : '世界消息'
      return heading+'。第'+(page.pick+1)+'页，共'+page.count+'页。'+page.lines.join(mode==='people'?'、':'')+'。'
    }
    const options=list()
    const position='第'+(pick+1)+'项，共'+options.length+'项。'
    const label=options[pick]
    if (mode==='confirm') {
      const audience=room.place+'的同房旅人'
      return (pick===0 ? '确认发言。轻点把“'+draft+'”发给'+audience+'。' :
        '取消发言。轻点放弃发给'+audience+'的草稿。')+position
    }
    if (mode==='say' && pick>0 && label!=='返回') return '轻点预览“'+label+'”，不会立即发送。'+position
    if (mode==='chat') {
      if (!chat.state().enabled) return (pick===0?'轻点加入语音房，加入后默认闭麦。':'返回房间，不加入语音房。')+position
      const listening=chatPhase==='ready' ? '继续收听' : chatPhase==='joining' ? '继续连接' : '等待恢复收听'
      return (pick===0?'返回房间，'+listening+'。':'退出语音房，停止收听，仍留在多人世界。')+position
    }
    const warning=mode==='room' && label==='看' && room.place.includes('吊桥') ? '注意，在吊桥上查看可能会跌落。' : ''
    return label+'。'+position+warning
  }
  function returnToRoom(message='') {
    if (mode==='chat' && chat.state().enabled)
      message=chatPhase==='ready' ? '语音房继续收听。' : chatPhase==='joining' ? '语音房仍在连接。' : '语音房已暂停。'
    show('room')
    chat.mute()
    read(message+'已返回'+room.place+'。'+focus())
  }
  function openMenu() {
    show('social')
    read('多人菜单。'+focus()+'滑动切换，轻点选择。')
  }
  function move(delta) {
    if (chat.state().transmitting) return
    clearNarration()
    const n=mode==='pages'||mode==='people' ? model().count : list().length
    if (n) pick=(pick+n+delta)%n
    render()
  }
  function announce(text) {
    const value=plain(text)
    if (!value || Array.from(value).length>40 || /[|$<>;；{}\\]/.test(value)) {
      flash('发言限 40 字，请简短说一句')
      return read('发言限40字，请简短说一句。')
    }
    draft=value
    // A repeated tap on a preset must not publish it to the room.
    show('confirm',1)
    readDraft()
  }
  function readDraft() {
    read('准备发到当前房间。'+draft+'。'+room.place+'的同房旅人都能看到。当前选中'+list()[pick]+'。说，确认发言，或者，取消。')
  }
  function send(text) {
    if (busy) { flash('正在发送，请稍候'); return read('正在发送，请稍候。') }
    busy=true
    // Stop listening to the old location before any movement can take effect.
    const travel=room.actions.includes(text) && !stationary.includes(text) && chat.state().enabled
    if (travel) chat.setRoom(null)
    show('room')
    const origin=room.place
    link.send(text).then(ok=>{
      if(closed)return
      busy=false
      if (ok && origin===room?.place) foley?.command(text)
      if (!ok && travel) chat.close()
      render()
    })
  }
  function act(label) {
    if (label==='同房旅人') {show('people');return readPage()}
    if (label==='声网语音房') {
      show('chat')
      return read('语音房。'+focus()+'连接后在此页长按会公开说话。双击返回游戏。')
    }
    if (label==='房间发言') {show('say');return read('请说出发言内容，核对后才能发出。'+focus())}
    if (label==='查看消息') {
      title='世界消息'
      pages=[]
      for (const text of history) {
        const lines=take(text)
        for(let i=0;i<lines.length;i+=5) pages.push(lines.slice(i,i+5))
      }
      if (!pages.length) pages=[['还没有新的消息']]
      show('pages')
      return readPage()
    }
    if (label==='多人菜单') return openMenu()
    if (label==='离开多人世界') return leave()
    if (label==='朗读消息') {show('room');return replay(false)}
    if (label==='语音输入') { show('room'); talk(); return }
    if (room.actions.includes(label) || common.includes(label)) send(label)
  }
  function press() {
    clearNarration()
    if (mode==='chat') {
      if (chat.state().transmitting) {chat.mute();return}
      if (pick===0 && !chat.state().enabled) return chat.join()
      if (pick===1 && chat.state().enabled) {
        chat.close()
        return returnToRoom('已退出语音房。')
      }
      return returnToRoom()
    }
    if (mode==='error') return leave()
    if (mode==='pages'||mode==='people') return returnToRoom()
    if (mode==='confirm') return pick===0 ? send('说 '+draft) : returnToRoom('发言已取消。')
    if (mode==='say') {
      if (pick===0) return talk()
      if (list()[pick]==='返回') return returnToRoom('发言已取消。')
      return announce(list()[pick])
    }
    if (mode==='room'||mode==='social') act(list()[pick])
  }

  function readPage() {
    const next=model().count>1 ? '可以说，下一页。' : ''
    read(focus()+next+'说，返回，继续冒险。')
  }
  function replay(includePlace) {
    const body=message.slice(0,140)
    return read(includePlace ? [room.place,body].filter(Boolean).join('。') : body || '还没有新的消息。')
  }
  function submit(text) {
    const turn=speaking
    speaking=undefined
    if (closed || chat.state().transmitting || !turn || typeof text!=='string') return
    clearNarration()
    const control=voiceControl(text)
    // A question may safely describe the latest snapshot, even if it changed
    // during recognition. Never treat it as a draft, consent or an action.
    if (control==='options' || guideRequest(text) || /^(帮助|操作帮助|怎么操作)[。！？!?]?$/.test(text.trim())) return describeOptions()
    if (turn.revision!==revision || turn.mode!==mode) {
      flash('地点已变化，请重新选择')
      return read('地点或行动已变化，请重新选择。')
    }
    const words = text.trim().replace(/[。！？!?]$/,'')
    if ((mode==='room'||mode==='social') && soundControl?.(words.replace(/\s/g,''))) return
    if (mode==='error') {
      if (/^(返回|返回单人冒险|离开多人世界)$/.test(words)) return leave()
      return read(failure+'。可以说，返回单人冒险。')
    }
    if (!room) return
    if (/^(当前选项|选中了什么|现在选中什么)$/.test(words)) return read(focus())
    if (mode==='people'||mode==='pages') {
      if (/^(返回|继续冒险|取消)$/.test(words)) return returnToRoom()
      if (words==='下一页'||words==='上一页') move(words==='下一页'?1:-1)
      return readPage()
    }
    if (control==='cancel' || (mode!=='room' && words==='返回')) {
      if (mode!=='room') {
        const cancelSpeech=mode==='confirm'||mode==='say'
        return returnToRoom(cancelSpeech?'发言已取消。':'')
      }
      return
    }
    if (mode==='confirm') {
      if (draft && /^(确认发言|确认发送)$/.test(words)) return send('说 '+draft)
      return readDraft()
    }
    if (mode==='say') {
      if (control==='scene' || /^(确认发言|确认发送)$/.test(words))
        return read('你在'+room.place+'。正在准备房间发言。'+focus()+'可以说出内容，或者说取消。')
      return announce(text)
    }
    if (mode==='social') {
      const action=!control && worldChoice(words,social)
      if (action==='语音输入') {show('room');return read('按住镜腿说话，松开发送。')}
      return action?act(action):readOptions(social)
    }
    if (mode!=='room') return
    // Replaying the last message is local. Sending 看 can cause a fall on the bridge.
    if (control==='scene') return /我在哪/.test(words) ? read('你在'+room.place+'。'+focus()) : replay(true)
    if (/^(离开多人世界|返回单人冒险)$/.test(words)) return leave()
    if (/^(读|朗读|听|读一下)(最新)?消息$/.test(words)) return act('朗读消息')
    const speech=words.match(/^(?:我想)?(?:对大家说|说话|说)[，,：: ]*(.*)$/)
    if (speech) return speech[1] ? announce(speech[1]) : act('房间发言')

    if (isAdviceQuestion(text)) return read('你在'+room.place+'。没有执行行动。想听选项，可以说，我能做什么。')
    const local=!control && worldChoice(words,voiceMenu().labels)
    if (local) return act(local)
    flash('请说一个行动，或说“这里有谁”')
    read('请说一个行动，或者说，我能做什么。')
  }
  return {model,move,press,submit,focus,connect:link.connect,
    place:()=>room?.place,
    back() {
      clearNarration()
      if (mode==='joining'||mode==='error') return leave()
      if (mode==='room') return openMenu()
      if (mode==='say'||mode==='confirm') return returnToRoom('发言已取消。')
      return returnToRoom()
    },
    canTalk:()=>!closed && (['room','say','people','pages','confirm','social','error'].includes(mode)||(mode==='chat'&&chat.state().phase==='ready')),
    pushRadio(){ if(mode!=='chat')return false; clearNarration(); chat.talk(); return true },
    mute:chat.mute,
    begin(){clearNarration();speaking={revision,mode}},
    close(){closed=true; clearNarration(); chat.close(); link.close()}
  }
}
