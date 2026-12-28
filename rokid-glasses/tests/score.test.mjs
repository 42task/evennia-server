import test from 'node:test'
import assert from 'node:assert/strict'
import {createScore,themeFor,tracks} from '../app/score.js'

test('TavernScore follows the original story IDs and server rooms, including hidden places',()=>{
  const expected=[
    'inn 临河客栈',
    'talk tea blade',
    'tree outside 临河客栈外 老树之巅',
    'echo carving 神殿遗迹 方尖碑 荒芜庭院',
    'ledge cell 地下通道 崖壁石台 漆黑地牢',
    'gate 残破门楼 城堡一角 内城墙下',
    'bridge wind crossed 深渊吊桥 吊桥中央 吊桥东岸',
    'battle wound parry 幽灵来袭 幽灵踉跄',
    'spirit lost 古墓守卫 潮水漫过',
    'hall tomb 墓前厅 古墓 公主古墓 蓝鸟墓 英雄墓 戴冠王后墓 女骑手墓 盾牌墓',
    'cliff sign 风暴海崖 海崖木牌 虚空大厅'
  ]
  for (const [i,keys] of expected.entries()) {
    const theme=String(i+1).padStart(2,'0')
    for (const key of keys.split(' ')) assert.equal(themeFor(key),theme,key)
    for (const variant of ['A','B']) assert.ok(tracks.includes(theme+variant))
  }
  assert.equal(new Set(tracks).size,25)
  assert.equal(themeFor('../song'),'11')
})

test('only settled visits rotate A/B, ending cues never loop and never retrigger on redraw',t=>{
  t.mock.timers.enable({apis:['setTimeout']})
  const heard=[]
  const score=createScore({track:(name,loop=true)=>heard.push([name,loop])})
  for (const scene of ['cliff','sign','bridge','cliff','wind','outside','tree','bridge','cliff','crossed']) {
    score.follow(scene)
    t.mock.timers.tick(scene==='bridge' && heard.length===1 ? 230 : 600)
  }
  assert.deepEqual(heard,[['11A',true],['07A',true],['03A',true],['07B',true],['11B',true],['07A',true]])
  for (const scene of ['victor','escape','旅途终章','freed','freed']) score.follow(scene)
  assert.deepEqual(heard.slice(6),[['End07A',false],['End09B',false],['End11A',false]])
})
