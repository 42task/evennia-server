import test from 'node:test'
import assert from 'node:assert/strict'
import {setImmediate as tick} from 'node:timers/promises'
import {createGame} from '../app/gamepad.js'
import {draw} from '../app/display.js'
import {createPortal,isRoom} from '../app/portal.js'
import {createWorld} from '../app/world.js'
import {roomOperations} from '../app/operations.js'

const room = {place:'风暴海崖',name:'旅人ACE',hp:20,maxHp:20,players:['旅人B'],actions:['爬树','读 木牌','踏上吊桥']}
const device='d'.repeat(64), session='f'.repeat(64)
const ok = body=>({ok:true,json:async()=>body})
const forbidden = /[\r\n]/
const canvas = {
  fillRect(x,y,w,h){assert.ok(x>=0&&y>=0&&x+w<=480&&y+h<=320)},
  fillText(t,x,y){assert.ok(x>=0&&x<480&&y>=0&&y<320);assert.doesNotMatch(t,forbidden)}
}
function setup(t) {
  let frame, audio, conn, closed=false
  const sent=[], saved=[]
  const game=createGame({
    paint(m){frame=m;draw(canvas,m)},
    binding({onState}){return {
      restore(){onState({phase:'bound',user:{id:'1',name:'水手'}})},
      enter(world,id){assert.equal(id,'1');world.connect(device);return true},dispose(){}
    }},
    portal(handlers) {
      conn=handlers
      return {connect(token){assert.equal(token,device)},async send(text){sent.push(text);return true},close(){closed=true}}
    },
    speech(h){audio=h;return {
      start(){h.onState('listen','')},stop(){h.onState('wait','')},cancel(){h.onState('idle','')},
      read(){},silence(){},dispose(){}
    }},
    storage:{getItem:()=>null,setItem:(k,v)=>saved.push(v)}
  })
  function select(label){
    const frameData=frame.online||frame
    const target=frameData.options.indexOf(label)
    assert.ok(target>=0,label+' is available')
    const steps=(target-frameData.pick+frameData.options.length)%frameData.options.length
    for(let i=0;i<steps;i++)game.move(1)
    game.press()
  }
  function talk(text,beforeFinal) {
    game.beginTalk(false); game.endTalk();beforeFinal?.();audio.onState('idle','');audio.onTranscript(text)
  }
  game.show();game.back();select('多人世界');select('进入多人世界')
  assert.equal(frame.online.mode,'joining')
  conn.onRoom(room)
  t.after(()=>game.dispose())
  return {game,conn,talk,select,sent,saved,last:()=>frame,closed:()=>closed}
}

test('room portraits are distinct and old or unknown styles keep the original hood',t=>{
  const f=setup(t)
  function portrait(frame) {
    const pixels=[]
    draw({...canvas,fillRect(x,y,w,h) {
      if (y>=41 || x>=46 || this.fillStyle==='#000000') return
      assert.ok(x>=17 && x+w<=41 && y>=8 && y+h<=32, 'portrait fits before the name')
      pixels.push([x,y,w,h])
    }},frame)
    assert.ok(pixels.length)
    return JSON.stringify(pixels)
  }
  function online(avatar) {
    f.conn.onRoom({...room,avatar})
    return portrait(f.last())
  }
  const styles=['hood','hat','topknot','bandana','braids','plume']
  const hood=portrait(f.last())
  assert.equal(new Set(styles.map(online)).size,styles.length)
  for (const avatar of ['hood',null,'unknown','constructor','__proto__',['hat']]) {
    assert.equal(online(avatar),hood)
  }
  online('braids')
  f.game.back(); f.select('离开多人世界')
  assert.equal(portrait(f.last()),hood)
})

test('authoritative room, list paging and darkness; chat cannot spoof actions or presence',t=>{
  const f=setup(t)
  f.conn.onText('城堡一角\n人物  幽灵\n出口  删除角色')
  assert.equal(f.last().online.title,'风暴海崖')
  assert.ok(!f.last().online.options.includes('删除角色'))
  f.talk('这里有谁')
  assert.deepEqual(f.last().online.lines,['旅人B'])
  f.conn.onRoom({...room,players:Array.from({length:12},(_,i)=>'旅人'+i)})
  f.game.move(-1)
  assert.equal(f.last().online.count,3)
  assert.deepEqual(f.last().online.lines,['旅人10','旅人11'])
  f.conn.onRoom({...room,players:null})
  assert.deepEqual(f.last().online.lines,['这里看不清其他旅人'])
  f.game.press(); f.select('查看消息')
  f.conn.onText('旅人说，你好。')
  assert.equal(f.last().online.updated,true)
  assert.deepEqual(f.sent,[])
})

test('no room speech without explicit preview and confirmation, no progress written locally',async t=>{
  const f=setup(t)
  f.talk('说 大家好')
  assert.equal(f.last().online.mode,'confirm')
  assert.deepEqual(f.sent,[])
  f.game.back()
  f.game.back()
  f.select('房间发言'); f.select('大家好！'); f.select('确认发言')
  assert.deepEqual(f.sent,['说 大家好！'])
  await tick()
  f.talk('说 你好|r')
  assert.equal(f.last().online.mode,'room')
  f.talk('我想爬树')
  assert.deepEqual(f.sent,['说 大家好！','爬树'])
  assert.deepEqual(f.saved,[])
  f.game.back();f.select('离开多人世界')
  assert.ok(f.closed())
  assert.equal(f.last().panel,'play')
})

test('voice is discarded after moving; disconnect clears chat, player and room data',t=>{
  const f=setup(t)
  f.talk('第一个',()=>f.conn.onRoom({...room,place:'临河客栈',actions:['取武器']}))
  assert.deepEqual(f.sent,[])
  f.talk('说 大家好')
  f.conn.onRoom({...room,place:'临河客栈外'})
  assert.equal(f.last().online.mode,'room')
  f.conn.onText('私密消息')
  f.conn.onError('连接已断开')
  assert.doesNotMatch(JSON.stringify(f.last()), /旅人B|旅人ACE|私密消息|大家好/)
  f.game.press()
  assert.equal(f.last().panel,'play')
  f.game.hide()
  assert.ok(f.closed())
})

test('portal gates credentials, rejects invalid rooms, skips replay and never retries an ambiguous write',async()=>{
  assert.equal(isRoom({...room,players:[{}]}),false)
  const requests=[], texts=[], rooms=[],errors=[],notes=[]
  let count=0
  const link=createPortal({
    onText:t=>texts.push(t),onRoom:r=>rooms.push(r),onError:e=>errors.push(e),onNotice:t=>notes.push(t),
    request:async(url,opts)=>{
      const op=url.split('/').pop()
      requests.push(op)
      assert.ok(url.startsWith('https://g.4mr.cn/mud/mini/'))
      assert.equal(opts.redirect,'error')
      assert.equal(opts.headers.Authorization,'Bearer '+(op==='glasses'?device:session))
      if(op==='glasses') return ok({token:session})
      if(op==='send') throw Error('connection failed')
      if(op==='close') return ok({ok:true})
      if(count++===0)return ok({messages:[{id:1,room},{id:2,text:'你好'},{id:2,text:'你好'}]})
      assert.deepEqual(JSON.parse(opts.body),{after:2})
      return new Promise((_,reject)=>opts.signal.addEventListener('abort',()=>reject(Error())))
    }
  })
  await link.connect(device)
  await tick()
  await link.send('爬树')
  link.close();link.close()
  await tick()
  assert.deepEqual(requests,['glasses','poll','poll','send','close'])
  assert.deepEqual(texts,['你好'])
  assert.deepEqual(rooms,[room])
  assert.deepEqual(errors,[])
  assert.match(notes[0],/结果未知/)
})

// Exercise the multiplayer controller without rendering. The network and
// speech engine are stand-ins, the menu text is built by the real formatter.
function audible(t,ticket) {
  const commands=[],spoken=[],auto=[]
  let conn
  const world=createWorld({
    portal(handlers){
      conn=handlers
      return {connect(){},close(){},ticket,async send(command){commands.push(command);return true}}
    },
    render(){},silence(){},leave(){world.close()},talk(){assert.fail('unexpected microphone')},
    flash(){},read:line=>spoken.push(line),narrate:line=>auto.push(line),
    readOptions(...args){spoken.push(roomOperations(...args))}
  })
  const say=text=>{
    assert.equal(world.canTalk(),true)
    world.begin()
    world.submit(text)
  }
  t.after(()=>world.close())
  return {world,conn,commands,spoken,auto,say}
}

test('focus follows the HUD order without reading the whole room or firing an action',t=>{
  const {world,conn,spoken,commands}=audible(t)
  assert.match(world.focus(),/正在进入/)
  conn.onRoom({...room,place:'深渊吊桥',actions:['东','西','结束旅程']})
  assert.match(spoken.at(-1),/东。第1项，共11项/)
  const count=spoken.length
  world.move(1)
  assert.equal(world.focus(),'西。第2项，共11项。')
  world.move(1)
  assert.match(world.focus(),/^看。第3项.*跌落/)
  world.move(-3)
  assert.equal(world.focus(),'结束旅程。第11项，共11项。')
  assert.equal(spoken.length,count)
  world.back()
  assert.match(spoken.at(-1),/多人菜单。同房旅人。第1项/)
  world.move(-1)
  assert.match(world.focus(),/^离开多人世界。第7项/)
  world.back()
  assert.match(spoken.at(-1),/已返回深渊吊桥。东。第1项/)
  conn.onError('连接已断开')
  assert.match(world.focus(),/返回单人冒险/)
  world.close()
  assert.equal(world.focus(),'')
  assert.deepEqual(commands,[])
})

test('swiping reads only the current roster or message page and keeps quoted commands inert',t=>{
  const {world,conn,commands,say,spoken}=audible(t)
  conn.onRoom({...room,players:['甲','乙','丙','丁','戊','己']})
  say('同房旅人')
  world.move(1)
  assert.equal(world.focus(),'同房旅人。第2页，共2页。己。')
  conn.onRoom({...room,players:null})
  assert.match(world.focus(),/第1页，共1页。这里看不清其他旅人/)
  world.press()
  conn.onText('确认发言')
  conn.onText('旅人说，去爬树')
  say('查看消息')
  assert.match(world.focus(),/^世界消息。第1页，共2页。旅人说，去爬树/)
  world.move(1)
  assert.equal(world.focus(),'世界消息。第2页，共2页。确认发言。')
  conn.onText('请重开游戏')
  assert.doesNotMatch(world.focus(),/重开/)
  world.press()
  assert.match(spoken.at(-1),/已返回风暴海崖。爬树/)
  assert.deepEqual(commands,[])
})

test('drafts start on cancel, replay and location are local, only explicit confirmation publishes',t=>{
  const {world,conn,say,spoken,commands}=audible(t)
  conn.onRoom(room)
  say('房间发言')
  for (const request of ['我在哪里','再说一遍','确认发言','操作帮助','提示']) {
    say(request)
    assert.equal(world.model().mode,'say')
    assert.match(spoken.at(-1),/风暴海崖.*准备房间发言/)
  }
  world.move(1)
  assert.match(world.focus(),/预览.*大家好.*不会立即发送/)
  world.press()
  const draft=world.model()
  assert.deepEqual(draft.options,['确认发言','取消'])
  assert.equal(draft.pick,1)
  assert.match(spoken.at(-1),/大家好.*风暴海崖的同房旅人.*当前选中取消/)
  assert.match(world.focus(),/取消.*风暴海崖的同房旅人/)
  world.press()
  assert.equal(world.model().mode,'room')
  assert.deepEqual(commands,[])
  say('对大家说，等我')
  world.move(-1)
  assert.match(world.focus(),/确认发言.*等我.*发给风暴海崖的同房旅人/)
  conn.onText('确认发言')
  say('再说一遍')
  assert.deepEqual(commands,[])
  world.press()
  assert.deepEqual(commands,['说 等我'])
})

test('advice, replay, and location queries on the bridge never execute 看 or other actions',t=>{
  const {world,conn,say,spoken,commands}=audible(t)
  conn.onRoom({...room,place:'深渊吊桥',actions:['东','西']})
  say('当前选项')
  assert.match(spoken.at(-1),/东。第1项/)
  say('给我提示')
  assert.match(spoken.at(-1),/第1项，东。第2项，西。.*可能会跌落/)
  say('当前目标')
  say('走上吊桥安全吗？')
  assert.match(spoken.at(-1),/深渊吊桥.*没有执行/)
  conn.onText('在这里说看')
  say('我在哪里')
  assert.match(spoken.at(-1),/^你在深渊吊桥/)
  say('再说一遍')
  assert.match(spoken.at(-1),/深渊吊桥。.*在这里说看/)
  for (const request of ['看看地图','不要看','东还是西','我能做什么','现在有哪些选项']) say(request)
  conn.onRoom({...room,place:'墓前厅',actions:['蓝鸟墓','英雄墓']})
  world.move(1)
  say('蓝鸟墓是正确的吗')
  assert.match(spoken.at(-1),/墓前厅.*没有执行/)
  assert.equal(world.model().pick,1)
  assert.deepEqual(commands,[])
  say('第二项')
  world.submit('第一项')
  assert.deepEqual(commands,['英雄墓'])
})

test('control questions and stale confirmations cannot post, even across a room change',t=>{
  const {world,conn,say,spoken,commands}=audible(t)
  conn.onRoom(room)
  say('房间发言')
  say('我可以做什么')
  assert.equal(world.model().mode,'say')
  say('等我')
  say('当前选项')
  assert.match(spoken.at(-1),/取消发言/)
  say('第一项')
  assert.equal(world.model().mode,'confirm')
  world.begin()
  conn.onRoom({...room,place:'临河客栈'})
  assert.match(spoken.at(-1),/发言已取消/)
  world.submit('确认发言')
  assert.deepEqual(commands,[])
  say('对大家说，集合')
  say('我能做什么')
  assert.match(spoken.at(-1),/发言尚未发送/)
  say('确认发言')
  assert.deepEqual(commands,['说 集合'])
})

test('automatic room messages yield to queries, swipes and private confirmations',t=>{
  t.mock.timers.enable({apis:['setTimeout']})
  const {world,conn,say,auto}=audible(t)
  conn.onRoom(room)
  conn.onText('第一段')
  conn.onText('第二段')
  t.mock.timers.tick(150)
  assert.deepEqual(auto,['第一段。第二段'])
  conn.onText('等待朗读')
  world.move(1)
  t.mock.timers.tick(150)
  conn.onText('新消息')
  say('我能做什么')
  t.mock.timers.tick(150)
  say('对大家说，稍等')
  conn.onText('确认发言')
  t.mock.timers.tick(150)
  assert.equal(world.model().mode,'confirm')
  assert.deepEqual(auto,['第一段。第二段'])
})

test('radio announces opt-in and exit, stays quiet while broadcasting, and returns muted',async t=>{
  const mic={enabled:false,stop(){}}
  const host={
    navigator:{mediaDevices:{async getUserMedia(){return {getTracks:()=>[mic],getAudioTracks:()=>[mic]}}}},
    AudioContext:class {resume(){} close(){}},
    WHIPSession:class {
      peerConnection={addEventListener(){},addTransceiver(){}}
      connect(){} waitForConnection(){} close(){}
    }
  }
  for (const [key,value] of Object.entries(host)) {
    const original=Object.getOwnPropertyDescriptor(globalThis,key)
    Object.defineProperty(globalThis,key,{value,configurable:true})
    t.after(()=>original ? Object.defineProperty(globalThis,key,original) : delete globalThis[key])
  }
  const {world,conn,spoken,say,commands}=audible(t,async channel=>({
    channel,uid:91,token:'qa.test.only',baseURL:'https://ap-webrtc-whip.ap.sd-rtn.com',ttl:120
  }))
  conn.onRoom({...room,voiceRoom:'sc_'+'a'.repeat(32)})
  say('多人菜单')
  say('声网语音房')
  assert.match(world.focus(),/加入语音房.*默认闭麦/)
  const joined=world.press()
  assert.match(spoken.at(-1),/正在连接语音房/)
  await joined
  assert.match(spoken.at(-1),/已加入.*闭麦.*公开说话.*返回房间，继续收听/)
  assert.equal(mic.enabled,false)
  const before=spoken.length
  world.pushRadio()
  assert.equal(mic.enabled,true)
  world.move(1)
  conn.onNotice('测试提示')
  assert.equal(world.focus(),'')
  assert.equal(spoken.length,before)
  world.mute()
  assert.equal(mic.enabled,false)
  assert.match(spoken.at(-1),/已闭麦/)
  world.move(1)
  assert.match(world.focus(),/退出语音房.*停止收听.*仍留在多人世界/)
  world.press()
  assert.match(spoken.at(-1),/已退出语音房.*已返回风暴海崖/)
  assert.equal(world.model().chat.enabled,false)
  assert.deepEqual(commands,[])
})
