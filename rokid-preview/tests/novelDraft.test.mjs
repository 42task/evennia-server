import assert from 'node:assert/strict'
import test from 'node:test'
import {tombs} from '../src/game.js'
import {novelDraft} from '../src/novelDraft.js'

function draft(kind, events, earlier=[]) {
  const result = novelDraft(kind, Object.freeze(events), Object.freeze(earlier))
  const {title, text} = result
  assert.ok(title.length && title.length<=12)
  const paragraphs = text.split('\n\n')
  assert.ok(paragraphs.length>=2 && paragraphs.length<=4 && paragraphs.every(Boolean))
  assert.ok(text.length>=135 && text.length<=290, title+' / '+text.length)
  assert.match(text,/我/)
  assert.doesNotMatch(text,/undefined|null|NaN/)
  assert.deepEqual(novelDraft(kind,events,earlier),result)
  return result
}

test('bridge chapters distinguish taking shelter after a fall from waiting out the wind',()=>{
  const quiet = draft('bridge',['bridge','wind','wait'])
  const armed = draft('bridge',['bridge','rushFall','chain','tree','north','inn','talk','tea','blade','leave','south','bridge','strap'])
  assert.notEqual(quiet.title,armed.title)
  assert.match(quiet.text,/麻绳.*垂下/)
  assert.doesNotMatch(quiet.text,/剑带|掌柜|守夜|石台/)
  assert.match(armed.text,/石台上.*铁链.*掌柜.*热茶.*铁剑.*剑带/s)
  for (const {text} of [quiet,armed]) assert.doesNotMatch(text,/公主|古墓|雷鸣阔剑|幽灵/)
})

test('the last carving and chosen door matter, with no encounter before drawing the sword',()=>{
  const titles=new Set()
  for (const [i,[name,image]] of tombs.entries()) {
    const result = draft('tomb',['gate','carving'+i,'carving'+i,'hall','tomb'+i])
    titles.add(result.title)
    assert.equal(result.text.split(image).length,2)
    assert.ok(result.text.includes(name))
    assert.doesNotMatch(result.text,/守卫|幽灵|地牢|握住|日出/)
  }
  assert.equal(titles.size,tombs.length)
  const {text}=draft('tomb',['gate','echo','hall','wrong1','passage','wrong3','returnGate','carving2','hall','tomb2'])
  assert.match(text,/庭院.*女骑手墓.*密道.*盾牌墓.*方尖碑.*戴冠王后墓/s)
})

test('an earlier choice can echo in the ending without forcing a fight or a rescue',()=>{
  const spared = draft('ending',['spirit','freed'],['talk'])
  const turned = draft('ending',['spirit','battle','wound','parry','freed'],['talk'])
  const fought = draft('ending',['spirit','battle','parry','victor'],['echo'])
  const left = draft('ending',['spirit','escape'])
  assert.match(spared.text,/掌柜.*守夜.*日出/s)
  assert.doesNotMatch(spared.text,/长矛|裂缝/)
  assert.match(turned.text,/劈.*架住.*掌柜.*日出/s)
  assert.doesNotMatch(turned.text,/刺了进去/)
  assert.match(fought.text,/刺了进去.*庭院/s)
  assert.doesNotMatch(fought.text,/衣袖|日出|掌柜/)
  assert.match(left.text,/离开.*船.*孤灯/s)
  assert.doesNotMatch(left.text,/架住|日出|掌柜|刺了进去/)
})

test('only the final injury decides which last scene to tell',()=>{
  for (const [event,detail] of [['rushFall',/冲/],['jumpFall',/跃/],['wrong3',/盾牌墓/],['wound',/长矛/]]) {
    const {text}=draft('lost',['rushFall','chain',event,'lost'])
    assert.match(text,detail)
    assert.match(text,/送回出发/)
    assert.doesNotMatch(text,/乘船|日出|架住/)
  }
  assert.match(draft('lost',['wrong2','passage','wrong0','lost']).text,/密道/)
  assert.match(draft('lost',['spirit','battle','wound','lost'],['talk']).text,/守夜/)
})

test('partial history omits unearned memories',()=>{
  assert.doesNotMatch(draft('bridge',['wait']).text,/客栈|掌柜|铁剑/)
  assert.doesNotMatch(draft('tomb',['tomb1']).text,/方尖碑|树根|幽灵/)
  assert.doesNotMatch(draft('ending',['freed']).text,/掌柜|庭院/)
  assert.doesNotMatch(draft('lost',['lost']).text,/桥板|石门|长矛/)
})
