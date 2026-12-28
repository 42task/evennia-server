import assert from 'node:assert/strict'
import test from 'node:test'
import {planComic} from '../src/comicPlan.js'
import {novelDraft} from '../src/novelDraft.js'

function plan(kind, events, text=novelDraft(kind,events).text) {
  const page={kind,events,text}
  const panels=planComic(page)
  assert.deepEqual(planComic(page),panels)
  assert.equal(panels.map(p=>p.caption).join(''),text)
  const images=panels.map(p=>p.art).filter(id=>id!=='interlude')
  assert.equal(images.length,new Set(images).size)
  assert.ok(images.length<=7)
  return images
}

test('crossing on foot never shows a sword, the inn, a fight or an unplayed ending',()=>{
  assert.deepEqual(plan('bridge',['bridge','wind','wait']),['coast','wind','east'])
  const edited='门楼里没有守夜人。我猜他也许去找掌柜喝茶了。\n\n我把手从绳子上松开。风里有一股铁剑生锈的味道。东岸已经到了。'
  const shots=plan('bridge',['bridge','wind','wait'],edited)
  assert.ok(shots.every(id=>['coast','wind','east'].includes(id)))
  assert.equal(shots.at(-1),'east')
})

test('illustrations follow the route through detours and the scabbard crossing',()=>{
  const events=['bridge','rushFall','chain','tree','north','inn','talk','tea','blade','leave','south','bridge','strap']
  const shots=plan('bridge',events)
  assert.ok(shots.includes('dash') || shots.includes('fall'))
  assert.ok(shots.includes('strap'))
  assert.equal(shots.at(-1),'east')
  const order=['coast','dash','fall','chain','tree','inn','keeper','tea','sword','strap','cross','east']
  assert.deepEqual(shots,order.filter(id=>shots.includes(id)))
  const jump=plan('bridge',['bridge','wind','jumpFall','chain','bridge','wind','wait'])
  assert.ok(jump.includes('fall'))
  assert.ok(!jump.includes('dash'))
})

test('a wrong door can add the dungeon, but reaching a tomb never draws the sword',()=>{
  for (let i=0;i<5;i++) {
    const start=['gate','carving'+i,'hall']
    const direct=plan('tomb',[...start,'tomb'+i])
    assert.deepEqual(direct,['gate','hall','tomb'])
    const detour=plan('tomb',[...start,'wrong'+((i+1)%5),'passage','tomb'+i])
    assert.deepEqual(detour,['gate','hall','cell','tomb'])
  }
})

test('a peaceful choice, a duel and a defeat illustrate only the chosen outcome',()=>{
  for (const ending of ['freed','escape']) {
    assert.deepEqual(plan('ending',['spirit',ending]),['spirit',ending])
  }
  for (const ending of ['freed','victor','escape']) {
    assert.deepEqual(plan('ending',['spirit','battle','parry',ending]),['spirit','battle',ending])
  }
  for (const injury of ['rushFall','wrong2','wound']) {
    const failed=plan('lost',[injury,'lost'])
    assert.equal(failed.at(-1),'lost')
    assert.ok(!failed.some(id=>['east','tomb','freed','victor','escape'].includes(id)))
  }
})

test('edits round-trip exactly, including dialogue, line breaks and compound emoji',()=>{
  const events=['bridge','wind','wait']
  const text='我记得他问我「风停了吗？」\n\n我抬起手指，等雨先落在掌心里。\n“没有。”我说，“不过，绳子松了。”'
  const panels=planComic({text,events})
  assert.equal(panels.map(p=>p.caption).join(''),text)
  assert.ok(panels.every(p=>!/^\s*[！？。、「」”]/.test(p.caption)))
  const long='👩‍🚀风'.repeat(500)
  const storyboard=planComic({text:long,events})
  assert.ok(storyboard.some(p=>p.art==='interlude'))
  assert.ok(storyboard.every(p=>!p.caption.replaceAll('👩‍🚀','').includes('‍')))
  assert.equal(storyboard.map(p=>p.caption).join(''),long)
  const manuscript='潮'.repeat(3000)
  const lengths=planComic({text:manuscript,events}).map(p=>p.caption.length)
  assert.ok(lengths.every(length=>length>=15 && length<=50))
  assert.equal(lengths.reduce((a,b)=>a+b),3000)
})

test('short and incomplete archives never invent a route',()=>{
  assert.deepEqual(planComic({text:'我回来了。',events:['lost']}),[{art:'lost',caption:'我回来了。'}])
  assert.deepEqual(planComic({text:'我回来了。',events:['__proto__','unknown']}),[{art:'interlude',caption:'我回来了。'}])
  assert.deepEqual(planComic({text:'  '}),[])
})
