import test from 'node:test'
import assert from 'node:assert/strict'
import {initial,input,tombs,view} from '../app/shared/game.js'
import {resolve} from '../app/shared/intent.js'
import {guideRequest,guidance,isAdviceQuestion} from '../app/guidance.js'

function walk(s,...commands) {
  for (const key of commands) {
    const pick=view(s).actions.findIndex(a=>a.command===key)
    assert.notEqual(pick,-1,key+' at '+s.scene)
    s=input({...s,pick},'ok')
  }
  return s
}

test('goals and hints stay distinct from the operations menu, keeper and commands',()=>{
  for (const q of ['当前目标','我的目标是什么？','下一步做什么','请问接下来我该做什么'])
    assert.equal(guideRequest(q),'goal',q)
  for (const q of ['提示','给我提示','再提示一下','线索','回忆线索','该怎么办','请再给我一点提示吧','回忆一下线索'])
    assert.equal(guideRequest(q),'hint',q)
  for (const q of ['我可以做什么','掌柜，给我提示','提示，然后上桥','我的状态','不要提示','上桥',null])
    assert.equal(guideRequest(q),undefined)
})

test('advice questions never masquerade as actions, even without ASR punctuation',()=>{
  for (const q of ['走上吊桥安全吗','我应该选蓝鸟墓吗','蓝鸟墓是正确的吗？','向前冲安全吗',
    '掌柜，吊桥安全吗？','请问掌柜，选哪扇门','我能推开蓝鸟墓吗',
    '结束旅程就通关了吗','要不要上桥','该不该进店','我该选哪一扇门','选第几项','选择第一个对不对',
    '格挡会怎么样','会不会从吊桥掉下去','过桥安不安全','要进英雄墓吗'])
    assert.equal(isAdviceQuestion(q),true,q)
  for (const q of ['对大家说，蓝鸟墓对吗','能不能帮我看看木牌？',
    '请替我选择第一项','山里的雨是不是快停了？','今晚还有房吗','木牌是你写的吗','幽灵还在吗','我在哪里','我可以做什么','取消',null])
    assert.equal(isAdviceQuestion(q),false,q)
})

test('all reachable scenes have progressive guidance and speak only legal commands',()=>{
  const scenes=new Set(), seen=new Set(), queue=[initial([],0)]
  for (const s of queue) {
    const key=[s.scene,s.hp,s.told,s.tea,s.sword,s.inn,s.clue,s.relic,s.sign].join()
    if (seen.has(key)) continue
    seen.add(key)
    scenes.add(s.scene)
    const {actions}=view(s)
    const safe=s.clue?s:{...s,get seal(){assert.fail('read an undiscovered seal')}}
    const goal=guidance(safe), more=guidance(safe,true)
    assert.notEqual(goal,more)
    for (const line of [goal,more]) {
      assert.ok(line && line.length<=55,s.scene)
      for (const [,command] of line.matchAll(/「([^」]+)」/g)) {
        const index=actions.findIndex(a=>a.command===command)
        assert.notEqual(index,-1,s.scene+' '+command)
        assert.equal(resolve(command,actions),index,command)
      }
    }
    for (const [pick,a] of actions.entries()) {
      for (const label of [a.title,a.command]) {
        assert.equal(isAdviceQuestion(label),false,label)
        assert.equal(guideRequest(label),undefined,label)
      }
      if (a.to!=='new') queue.push(input({...s,pick},'ok'))
    }
  }
  assert.equal(scenes.size,26)
  for (const detail of [false,true])
    assert.equal(new Set(['freed','victor','escape'].map(scene=>guidance({scene},detail))).size,3)
})

test('the hall and prison lead back to the obelisk until it has actually been read',()=>{
  for (const [i,[door,image]] of tombs.entries()) {
    const gate=walk(initial([],i/5),'上桥','抓紧绳索','等风停','东')
    const hall=walk(gate,'下')
    assert.match(guidance(hall,true),/「上」/)
    const cell=walk(hall,door)
    assert.match(guidance(cell,true),/「返回庭院」/)
    const informed=walk(cell,'返回庭院','看方尖碑','下')
    assert.ok(!guidance(informed).includes(image))
    assert.ok(guidance(informed,true).includes(image))
    assert.ok(!guidance(informed,true).includes(door))
    assert.equal(walk(informed,door).scene,'tomb')
    assert.match(guidance(walk(informed,tombs[(i+1)%5][0]),true),/「走密道」/)
  }
})

test('a bridge fall leads to recovery, and the oath is offered only after learning it',()=>{
  const ledge=walk(initial([],0),'上桥','向前冲')
  assert.match(guidance(ledge,true),/攀链/)
  const inn=walk(ledge,'攀链','爬树','北','进店')
  assert.match(guidance(inn,true),/喝茶/)
  const bridge=walk(inn,'喝茶','掌柜 古堡怎么走','取武器','出店','南','上桥')
  assert.match(guidance(bridge,true),/扣住桥索/)
  const spirit=walk(bridge,'扣住桥索','东','看方尖碑','下','蓝鸟墓','取武器')
  for (const state of [spirit,walk(spirit,'攻击 幽灵','格挡')]) {
    assert.match(guidance(state,true),/我来换你守夜/)
    assert.doesNotMatch(guidance({...state,told:false},true),/守夜|誓言/)
  }
})
