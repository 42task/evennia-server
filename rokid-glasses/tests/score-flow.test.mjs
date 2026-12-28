import test from 'node:test'
import assert from 'node:assert/strict'
import {createGame} from '../app/gamepad.js'

// Exercise the controller, score, action cues and player together. Record new
// sources separately from resumes so a restart cannot masquerade as a pause.
function device(t) {
  t.mock.timers.enable({apis:['setTimeout']})
  const original=Object.getOwnPropertyDescriptor(globalThis,'AudioPlayer')
  const storage=new Map(), tracks=[], effects=[], sent=[]
  globalThis.AudioPlayer=class {
    onCanplay(fn){ this.ready=fn }
    onEnded(){}
    onError(){}
    set src(path){
      this.name=path.split('/').pop().replace('.ogg','')
      const channel=this.loop ? tracks : effects
      channel.push(this)
      this.ready()
    }
    play(){ this.playing=true }
    pause(){ this.playing=false }
    stop(){ this.playing=false }
    destroy(){ this.destroyed=true }
  }
  let game, frame, voice, connection
  function start() {
    game?.dispose()
    game=createGame({
      paint(model){frame=model},
      storage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},
      binding:({onState})=>({
        restore(){onState({phase:'bound',user:{id:'1',name:'旅人'}})},
        enter(){return true},dispose(){}
      }),
      speech(h){
        voice=h
        return {
          start(){h.onState('listen','')},stop(){h.onState('wait','')},cancel(){h.onState('idle','')},
          read(){h.onSpeaking(true)},silence(){h.onSpeaking(false)},dispose(){}
        }
      },
      portal(h){
        connection=h
        return {async send(text){sent.push(text);return true},ticket:()=>new Promise(()=>{}),close(){}}
      }
    })
    game.show()
    return game
  }
  function select(label) {
    const {options,pick}=frame.online || frame
    const target=options.indexOf(label)
    assert.ok(target>=0,label+' is available')
    for (let n=(target-pick+options.length)%options.length;n>0;n--) game.move(1)
    game.press()
  }
  function say(text) {
    game.beginTalk(false); game.endTalk()
    voice.onState('idle',''); voice.onTranscript(text)
  }
  t.after(()=>{
    game.dispose()
    if (original) Object.defineProperty(globalThis,'AudioPlayer',original)
    else delete globalThis.AudioPlayer
  })
  return {start,select,say,tracks,effects,sent,tick:ms=>t.mock.timers.tick(ms),portal:()=>connection}
}

const names=players=>players.map(p=>p.name)

test('the sign keeps the coast music, a quick path to the inn skips the road, hide cancels a pending cue',t=>{
  const {start,select,tracks,effects,tick}=device(t)
  const game=start()
  select('读一读木牌')
  tick(600)
  assert.deepEqual(names(tracks),['11A'])
  select('爬上老树'); tick(200)
  select('沿北边小路走'); tick(200)
  select('走进客栈'); tick(549)
  assert.deepEqual(names(tracks),['11A'])
  tick(1)
  assert.deepEqual(names(tracks),['11A','01A'])
  select('从桶里取剑')
  assert.deepEqual(names(effects),['interact','climb','grass1','door','draw'])
  game.hide(); tick(1000)
  assert.deepEqual(names(tracks),['11A','01A'])
  assert.ok([...tracks,...effects].every(p=>p.destroyed))
  game.show()
  assert.deepEqual(names(tracks),['11A','01A','02A'])
  assert.equal(effects.length,5)
})

test('menu and voice switches persist independently across cold starts without moving the player',t=>{
  const {start,select,say,tracks,effects,tick}=device(t)
  const game=start()
  game.back(); select('关闭背景音乐')
  assert.equal(tracks[0].destroyed,true)
  say('关闭动作音效')
  start()
  select('读一读木牌')
  tick(600)
  assert.equal(tracks.length,1)
  assert.equal(effects.length,0)
  say('开启背景音乐')
  assert.equal(tracks.at(-1).playing,true)
  select('爬上老树')
  assert.equal(effects.length,0)
  say('开启动作音效')
  select('沿北边小路走')
  assert.deepEqual(names(effects),['grass1'])
  start()
  assert.equal(tracks.at(-1).name,'03A')
  select('走进客栈')
  assert.equal(effects.at(-1).name,'door')
})

test('only authoritative room changes and accepted actions sound, with silence during capture and voice chat',async t=>{
  const {start,select,say,portal,tracks,effects,tick,sent}=device(t)
  const game=start()
  game.back(); select('多人世界'); select('进入多人世界')
  const {onRoom,onText}=portal()
  const cliff={place:'风暴海崖',name:'旅人',players:[],actions:['读 木牌','爬树'],hp:20,weapon:'徒手'}
  onRoom(cliff)
  onText('临河客栈。取武器。')
  onRoom({...cliff})
  select('读 木牌')
  assert.deepEqual(sent,['读 木牌'])
  assert.equal(effects.length,0)
  await Promise.resolve()
  assert.deepEqual(names(effects),['interact'])
  const inn={...cliff,place:'临河客栈',actions:['取武器'],voiceRoom:'sc_'+'a'.repeat(32)}
  onRoom(inn); tick(300); onRoom({...inn}); tick(250)
  assert.deepEqual(names(tracks),['11A','01A'])
  const armed={...inn,weapon:'短剑'}
  onRoom(armed); onRoom({...armed}); onRoom({...armed,hp:18})
  assert.deepEqual(names(effects),['interact','door','draw','hurt'])
  const theme=tracks.at(-1)
  game.beginTalk(false)
  assert.equal(theme.playing,false)
  assert.equal(effects.at(-1).destroyed,true)
  game.endTalk()
  assert.equal(theme.playing,false)
  game.cancelTalk()
  assert.equal(theme.playing,true)
  game.back(); select('声网语音房'); select('加入语音房')
  assert.equal(theme.playing,false)
  select('退出语音房')
  assert.equal(theme.playing,true)
  assert.equal(tracks.length,2)
  say('关闭音乐')
  assert.equal(theme.destroyed,true)
  say('开启音乐')
  assert.equal(tracks.at(-1).name,'01B')
  assert.deepEqual(sent,['读 木牌'])
  game.back(); select('离开多人世界')
  onRoom({...inn,place:'深渊吊桥'})
  tick(550)
  assert.deepEqual(names(tracks),['11A','01A','01B','11B'])
})
