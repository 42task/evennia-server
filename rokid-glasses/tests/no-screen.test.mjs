import test from 'node:test'
import assert from 'node:assert/strict'
import {createGame} from '../app/gamepad.js'
import {initial,view,input,endings} from '../app/shared/game.js'

// Deliberately omit paint and all canvas/DOM APIs. Choices on the complete
// routes below come exclusively from the text handed to the speech engine.
function traveler(t,start,reader=true) {
  const save='coast.game.1.guest'
  const data=new Map([[save,JSON.stringify(start)],['coast.reader.1',reader?'1':'0']])
  const heard=[]
  let voice,game
  function boot() {
    game?.dispose()
    game=createGame({
      storage:{getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)},
      binding:({onState})=>({restore(){onState({phase:'unbound'})},dispose(){}}),
      speech(h){
        voice=h
        return {
          start(){h.onState('listen','')},stop(){h.onState('wait','')},cancel(){h.onState('idle','')},
          read(line){heard.push(line)},silence(){},dispose(){}
        }
      }
    })
    game.show()
  }
  function say(text) {
    game.beginTalk(false);game.endTalk()
    voice.onState('idle','')
    voice.onTranscript(text)
    return heard.at(-1)
  }
  function choose(match) {
    const item=Array.from(heard.at(-1).matchAll(/第(\d+)项，([^。]+)/g)).find(m=>match.test(m[2]))
    assert.ok(item,'missing '+match+' in '+heard.at(-1))
    return say('第'+item[1]+'项')
  }
  boot()
  t.after(()=>game.dispose())
  return {boot,say,choose,heard,state:()=>JSON.parse(data.get(save)),control:()=>game}
}

test('a listener can solve all five inscriptions after a reboot and reach each ending',t=>{
  const finished=new Set()
  for (let i=0;i<5;i++) {
    const f=traveler(t,initial([],i/5))
    f.choose(/爬上老树/); f.choose(/沿北边/); f.choose(/走进客栈/)
    f.choose(/打听古堡/); f.choose(/取剑/); f.choose(/离开客栈/)
    f.choose(/返回海崖/); f.choose(/吊桥/); f.choose(/扣住桥索/); f.choose(/门楼/)
    const before=f.state()
    assert.match(f.say('重听碑文'),/还没有读过/)
    assert.deepEqual(f.state(),before)
    f.say('我可以做什么')
    f.choose(/看方尖碑/); f.choose(/石阶/)
    f.boot()
    assert.match(f.heard.at(-1),/可以说，重听碑文/)
    const hall=f.state()
    assert.match(f.say('蓝鸟墓是正确的吗'),/没有执行/)
    const clue=f.say('重听碑文')
    const choice=[[/蓝鸟/,/蓝鸟墓/],[/策马/,/女骑手墓/],[/王冠/,/戴冠王后墓/],
      [/盾牌/,/盾牌墓/],[/白发/,/英雄墓/]].find(([image])=>image.test(clue))
    assert.ok(choice,clue)
    assert.deepEqual(f.state(),hall)
    f.say('我能做什么')
    f.choose(choice[1]);f.choose(/雷鸣阔剑/)
    if (i%3===0) f.choose(/誓言/)
    if (i%3===1) { f.choose(/迎战/);f.choose(/格挡/);f.choose(/裂缝/) }
    if (i%3===2) f.choose(/离开/)
    const last=f.state()
    assert.ok(f.heard.at(-1).includes(endings[last.scene]))
    assert.match(f.heard.at(-1),/新结局/)
    finished.add(last.scene)
    // The only option left must not silently delete a completed journey.
    f.control().press()
    assert.match(f.heard.at(-1),/保留进度/)
    f.say('第二项')
    assert.deepEqual(f.state(),last)
    f.say('取消')
    assert.deepEqual(f.state(),last)
  }
  assert.deepEqual(finished,new Set(['freed','victor','escape']))
})

test('the risk of opening a door without the clue can be heard again without taking damage',t=>{
  const f=traveler(t,initial([],0))
  f.choose(/吊桥/); f.choose(/抓紧/); f.choose(/垂下/); f.choose(/门楼/)
  assert.match(f.choose(/石阶/),/推门会失去一颗心/)
  assert.match(f.say('再说一遍'),/推门会失去一颗心/)
  assert.match(f.say('听取提示'),/回去找方尖碑/)
  f.say('返回方尖碑')
  assert.equal(f.state().scene,'gate')
  assert.equal(f.state().hp,3)
})

test('goals, risk queries and graduated hints never move, even with reading disabled',t=>{
  const bridge=input(initial([],0),'ok')
  const f=traveler(t,bridge,false)
  assert.match(f.say('当前目标'),/稳住/)
  assert.match(f.say('提示'),/抓紧绳索/)
  assert.match(f.say('向前冲安全吗'),/没有执行/)
  assert.match(f.say('我的状态'),/深渊吊桥.*3颗心.*徒手/)
  assert.deepEqual(f.state(),bridge)
  f.say('抓紧右侧绳索还是向前冲')
  assert.deepEqual(f.state(),bridge)
  f.say('抓紧右侧绳索')
  assert.equal(f.state().scene,'wind')
  assert.match(f.say('提示'),/时机|风/)
  assert.doesNotMatch(f.heard.at(-1),/「等风停」/)
})

test('every spoken action title is playable verbatim through native speech',t=>{
  const seen=new Set(), queue=[initial([],0)]
  for(const s of queue) {
    const key=[s.scene,s.sword,s.tea,s.told,s.clue,s.hp].join()
    if(seen.has(key)) continue
    seen.add(key)
    for(const [pick,action] of view(s).actions.entries()) {
      if(action.to==='new') continue
      const after=input({...s,pick},'ok')
      queue.push(after)
      const label=s.scene+' '+action.title
      if (seen.has(label)) continue
      seen.add(label)
      const f=traveler(t,s)
      assert.ok(f.heard[0].includes(action.title))
      f.say(action.title)
      assert.deepEqual(f.state(),after,label)
      f.control().hide()
    }
  }
})

test('navigation names the final selection and page, stops at capture, and menu numbers work',t=>{
  t.mock.timers.enable({apis:['setTimeout']})
  const f=traveler(t,initial([],0)), game=f.control()
  game.move(1);game.move(1)
  t.mock.timers.tick(110)
  assert.equal(f.heard.length,2)
  assert.match(f.heard.at(-1),/爬上老树。第3项，共3项/)
  game.move(1);t.mock.timers.tick(110)
  assert.match(f.heard.at(-1),/打开菜单/)
  game.press()
  assert.match(f.heard.at(-1),/第4项，冒险手记/)
  assert.match(f.say('当前选项'),/继续冒险。第1项/)
  assert.match(f.say('第四项'),/第1页.*冒险手记.*3 颗心/)
  game.move(1);t.mock.timers.tick(110)
  assert.match(f.heard.at(-1),/第2页.*结局图鉴/)
  game.move(-1);game.beginTalk(false)
  const count=f.heard.length
  t.mock.timers.tick(200)
  assert.equal(f.heard.length,count)
  game.cancelTalk();game.move(1);game.hide()
  t.mock.timers.tick(200)
  assert.equal(f.heard.length,count)
  assert.equal(f.state().steps,0)
})

test('remaining health and the way back are audible after a fall',t=>{
  const f=traveler(t,initial([],0))
  f.choose(/吊桥/)
  assert.match(f.choose(/冲过去/),/崖壁石台.*2颗心/)
  assert.match(f.say('当前目标'),/海崖/)
  assert.match(f.say('提示'),/攀链/)
  f.say('攀链')
  assert.match(f.say('提示'),/客栈/)
})
