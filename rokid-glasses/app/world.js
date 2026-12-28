import {createPortal} from './portal.js'
import {resolve} from './shared/intent.js'
import {createChat} from './chat.js'

const aliases = {
  爬树:'上树 老树 爬上 大树 树顶', 北边小路:'向北 北边 往北 走北 北 去客栈',
  进店:'进门 进去 走进客栈 进客栈', 出店:'出门 离开客栈 出去', 取武器:'拿剑 取剑 拿武器 拔剑',
  返回海崖:'回海崖 向南 南边', 踏上吊桥:'过桥 上桥 去吊桥', '读 木牌':'读牌 木牌 看牌',
  '看 方尖碑':'石碑 碑文 方尖碑', 走下石阶:'下楼 下去 向下', 走上石阶:'上楼 上去',
  东:'往东 向东 东边', 西:'往西 向西 西边', '攻击 幽灵':'攻击幽灵 打幽灵', 格挡:'防御 挡住',
  '掌柜 古堡怎么走':'问掌柜 打听古堡', 状态:'查看状态 血量', 在线:'谁在线', 背包:'行囊'
}
const social = ['同房旅人','声网语音房','房间发言','查看消息','语音输入','朗读消息','离开多人世界']
const take = (text,n=20) => {
  const chars = Array.from(text), result = []
  for (let i=0; i<chars.length; i+=n) result.push(chars.slice(i,i+n).join(''))
  return result
}
const plain = text => text.replace(/[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]+/g,' ').replace(/\s+/g,' ').trim()
const changed = (a,b) => a.place!==b.place || a.voiceRoom!==b.voiceRoom || JSON.stringify(a.actions)!==JSON.stringify(b.actions)
const stationary = ['读 木牌','看 古井','看 武器桶','看 掌柜','看 石棺','看 方尖碑','取武器','对话','爬树','摸索','格挡','看 墙']

// Presence and the action menu only change on a server room packet. Messages
// (including other people's speech) are display-only, even if they look like UI.
export function createWorld({portal=createPortal,render,flash,leave,talk,silence,read,
  foley,follow,onChat,soundControl}) {
  let room, mode='joining', pick=0, message='', draft='', pages=[], title='', failure=''
  let closed=false, busy=false, revision=0, speaking=-1, updated=false
  const history=[]
  function note(text) {
    if (closed) return
    const value=plain(text)
    if (!value) return
    message=value.slice(0,2048)
    history.unshift(message)
    if (history.length>18) history.pop()
    if (mode==='pages') updated=true
    render()
  }
  function show(next) {
    mode=next
    pick=0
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
      if (mode==='joining' || mode==='room' || mode==='confirm') show('room')
      if (prior && mode==='room') flash('地点或行动已更新')
    }
    if (prior && prior.place===r.place && prior.players && r.players) {
      const arrived = r.players.filter(x=>!prior.players.includes(x))
      const gone = prior.players.filter(x=>!r.players.includes(x))
      if (arrived.length || gone.length) note([arrived.length && arrived.join('、')+' 来了',gone.length && gone.join('、')+' 离开了'].filter(Boolean).join('。'))
    }
    render()
  }
  const link = portal({onRoom:snapshot,onText:note,onError:text=>{
    if (closed) return
    chat.close()
    silence()
    failure=text; room=null; message=draft=''; pages=[]; history.length=0
    follow?.(null)
    show('error')
  },onNotice:flash})
  const chat=createChat({ticket:key=>link.ticket(key),notify(){
    if (closed) return
    onChat?.(chat.state().enabled)
    render()
  }})
  function list() {
    if (mode==='chat') return chat.state().enabled ? ['返回房间，继续收听','退出语音房'] : ['加入语音房','返回房间']
    if (mode==='room') return Array.from(new Set([...room.actions,'同房旅人','房间发言','查看消息','看','背包','状态','在线','多人菜单']))
    if (mode==='social') return social
    if (mode==='confirm') return ['确认发言','取消']
    if (mode==='say') return ['说一句话','大家好！','一起去古堡吗？','请等我一下。','返回']
    if (mode==='error') return ['返回单人冒险']
    return []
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
  function move(delta) {
    if (chat.state().transmitting) return
    const n=mode==='pages'||mode==='people' ? model().count : list().length
    if (n) pick=(pick+n+delta)%n
    render()
  }
  function announce(text) {
    const value=plain(text)
    if (!value || Array.from(value).length>40 || /[|$<>;；{}\\]/.test(value)) return flash('发言限 40 字，请简短说一句')
    draft=value
    show('confirm')
  }
  function send(text) {
    if (busy) return flash('正在发送，请稍候')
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
    if (label==='同房旅人') return show('people')
    if (label==='声网语音房') return show('chat')
    if (label==='房间发言') return show('say')
    if (label==='查看消息') {
      title='世界消息'
      pages=[]
      for (const text of history) {
        const lines=take(text)
        for(let i=0;i<lines.length;i+=5) pages.push(lines.slice(i,i+5))
      }
      if (!pages.length) pages=[['还没有新的消息']]
      return show('pages')
    }
    if (label==='多人菜单') return show('social')
    if (label==='离开多人世界') return leave()
    if (label==='朗读消息') {show('room'); if(message)read(message.slice(0,140)); return}
    if (label==='语音输入') { show('room'); talk(); return }
    if (room.actions.includes(label) || ['看','背包','状态','在线'].includes(label)) send(label)
  }
  function press() {
    if (mode==='chat') {
      if (chat.state().transmitting) {chat.mute();return}
      if (pick===0 && !chat.state().enabled) return chat.join()
      if (pick===1 && chat.state().enabled) chat.close()
      return show('room')
    }
    if (mode==='error') return leave()
    if (mode==='pages'||mode==='people') return show('room')
    if (mode==='confirm') return pick===0 ? send('说 '+draft) : show('room')
    if (mode==='say') {
      if (pick===0) return talk()
      if (list()[pick]==='返回') return show('room')
      return announce(list()[pick])
    }
    if (mode==='room'||mode==='social') act(list()[pick])
  }
  function submit(text) {
    if (closed || !room || speaking!==revision) return flash('地点已变化，请重新选择')
    if (mode==='say') return announce(text)
    if (mode!=='room') return
    const words = text.trim().replace(/[。！？]$/,'')
    if (soundControl?.(words.replace(/[!?]$/,'').replace(/\s/g,''))) return
    if (/^(?:我想)?(?:对大家说|说话|说)[，,：: ]*.+/.test(words)) return announce(words.replace(/^(?:我想)?(?:对大家说|说话|说)[，,：: ]*/,''))
    if (/^(这里有谁|附近有谁|同房玩家|同房旅人|看看周围的人)$/.test(words)) return act('同房旅人')
    if (/^(消息|查看消息|查看记录)$/.test(words)) return act('查看消息')
    if (/^(状态|背包|在线|看)$/.test(words)) return act(words)
    const choices=list().map(command=>({title:command,command,words:aliases[command]||''}))
    const i=resolve(words,choices)
    if (typeof i==='number') return act(choices[i].command)
    if (i==='journal') return act('背包')
    if (i==='help') return show('social')
    flash('请说一个行动，或说“这里有谁”')
  }
  return {model,move,press,submit,connect:link.connect,
    place:()=>room?.place,
    back() { chat.mute(); if (mode==='joining'||mode==='error') leave(); else show(mode==='room'?'social':'room') },
    canTalk:()=>mode==='room'||mode==='say'||(mode==='chat'&&chat.state().phase==='ready'),
    pushRadio(){ if(mode!=='chat')return false; chat.talk(); return true },
    mute:chat.mute,
    begin(){speaking=revision},
    close(){closed=true; chat.close(); link.close()}
  }
}
