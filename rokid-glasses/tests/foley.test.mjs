import test from 'node:test'
import assert from 'node:assert/strict'
import {initial,input,tombs,view} from '../app/shared/game.js'
import {createFoley,effects} from '../app/foley.js'

function fixture() {
  const heard=[]
  const foley=createFoley(name=>heard.push(name))
  function walk(commands,start=initial([],0)) {
    let state=start
    for (const command of commands) {
      const actions=view(state).actions
      const pick=actions.findIndex(a=>a.command===command)
      assert.notEqual(pick,-1,command+' at '+state.scene)
      const next=input({...state,pick},'ok')
      foley.story(state,actions[pick],next)
      state=next
    }
  }
  return {heard,walk,...foley}
}

test('committed actions follow the adventure, without speech or restart effects',()=>{
  const f=fixture()
  f.walk(['读木牌','爬树','北','进店','掌柜 古堡怎么走','取武器','喝茶','出店','南',
    '上桥','扣住桥索','东','看方尖碑','下','蓝鸟墓','取武器','攻击 幽灵','劈砍 幽灵','格挡','刺击 幽灵','重新开始'])
  assert.deepEqual(f.heard,['interact','climb','grass1','door','draw','drink','door2','grass2',
    'wood1','latch','stone1','interact','stone2','pickup','pickup','swing','hurt','block','hit'])
})

test('falls, leaps and a fatal fall each play once',()=>{
  const f=fixture()
  f.walk(['上桥','向前冲','攀链','上桥','抓紧绳索','跳跃','攀链','上桥','向前冲'])
  assert.deepEqual(f.heard,['wood1','jump','climb','wood2','latch','leap','climb2','wood3','hurt'])
})

test('the five door cues follow the selected seal, even on a wrong guess',()=>{
  const f=fixture()
  for (const [door] of tombs) f.walk([door],{...initial([],0),scene:'hall',clue:true})
  assert.deepEqual(f.heard,['pickup','stone4','magic','block','draw'])
})

test('room snapshots prioritize travel, weapon and injury over presence',()=>{
  const f=fixture()
  const a={place:'临河客栈外',hp:10,players:[]}
  const b={...a,place:'临河客栈',players:['甲']}
  const c={...b,weapon:'铁剑',players:[]}
  f.room(undefined,a)
  f.room(a,b)
  f.room(b,c)
  f.room(c,{...c,actions:['对话']})
  f.room(c,{...c,weapon:{},hp:null,players:null})
  f.room(c,{...c,hp:8,players:['乙']})
  f.room(c,{...c,players:['丙','丁']})
  f.room(b,{...b,players:[]})
  f.room({...a,place:'地下通道'},{...a,place:'风暴海崖'})
  assert.deepEqual(f.heard,['door','draw','hurt','arrive','leave','climb'])
})

test('only exact stationary commands produce audio, independent of room text',()=>{
  const f=fixture()
  for (const text of ['爬树','移动 红根 左','格挡','移动 黄根 下','点燃 木片','读 木牌',
    '移动 红根 上','移动 蓝根 左 再试','说 格挡','掌柜 爬树','取武器','进店','上','蓝鸟墓','constructor','__proto__',null])
    f.command(text)
  assert.deepEqual(f.heard,['climb','latch','block','latch','magic','interact'])
})

test('variants rotate independently and the package list covers exactly the reachable clips',()=>{
  const f=fixture()
  for (let i=0;i<4;i++) {
    f.walk(['爬树','北','进店','喝茶','出店','南','上桥','抓紧绳索','跳跃','攀链','上桥','向前冲'])
    f.walk(['上桥','抓紧绳索','等风停','东','看方尖碑','下','女骑手墓','走密道','蓝鸟墓',
      '取武器','攻击 幽灵','劈砍 幽灵','格挡','刺击 幽灵'])
  }
  f.command('读 木牌')
  f.command('点燃 木片')
  f.room({place:'墓前厅'},{place:'古墓'})
  f.room({place:'临河客栈'},{place:'临河客栈',weapon:'铁剑'})
  f.room({players:[]},{players:['甲']})
  f.room({players:['甲']},{players:[]})
  assert.deepEqual(f.heard.filter(n=>n.startsWith('drink')),['drink','drink2','drink3','drink'])
  assert.deepEqual([...new Set(f.heard)].sort(),[...effects].sort())
})
