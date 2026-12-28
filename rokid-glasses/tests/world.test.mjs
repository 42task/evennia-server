import test from 'node:test'
import assert from 'node:assert/strict'
import {setImmediate as tick} from 'node:timers/promises'
import {createGame} from '../app/gamepad.js'
import {draw} from '../app/display.js'
import {createPortal,isRoom} from '../app/portal.js'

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
