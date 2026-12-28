// Only the route can introduce a drawing. A character mentioning an oath, a
// sword or a ghost in an earlier chapter must never unlock a future scene.
const shots = {
  bridge:['coast'], sign:['coast'], rushFall:['dash','fall'], jumpFall:['fall'],
  chain:['chain'], tree:['tree'], inn:['inn'], talk:['keeper'], tea:['tea'], blade:['sword'],
  wait:['wind','east'], strap:['strap','cross','east'],
  gate:['gate'], hall:['hall'], passage:['hall'], returnHall:['hall'],
  spirit:['spirit'], battle:['battle'], wound:['battle'], parry:['battle'],
  freed:['freed'], victor:['victor'], escape:['escape'], lost:['lost']
}

function routeArt(events) {
  const art=new Set()
  for (const event of events) {
    if (/^carving[0-4]$/.test(event)) art.add('gate')
    else if (/^wrong[0-4]$/.test(event)) art.add('cell')
    else if (/^tomb[0-4]$/.test(event)) art.add('tomb')
    else if (Object.hasOwn(shots,event)) {
      for (const id of shots[event]) {
        if (id==='coast' && art.has('sword')) continue
        art.add(id)
      }
    }
  }
  return [...art]
}

const cues={
  coast:/木牌|海崖|闪电|吊桥/, dash:/冲|脚下一空|踩空|失足/, fall:/摔|半崖|跌|石台|砸/,
  chain:/铁链|古井|攀/, tree:/树|枝|小路/, inn:/客栈|店里|窗/, keeper:/掌柜|老板|教我/,
  tea:/茶|杯|回暖/, sword:/铁剑|木桶|剑鞘/, strap:/剑带|皮带|桥索|扣住/, cross:/侧身|挪|勒紧|没出|吃紧/,
  east:/东岸|门楼|幽蓝/, wind:/麻绳|绳索|绳子|垂下|风过|等风/,
  gate:/石碑|碑上|方尖碑|庭院|画像/, hall:/扇|门|前厅/, cell:/机关|地牢|陷阱|石板|树根|密道/,
  tomb:/石棺|悬|古剑|闷雷/, spirit:/取剑|握住|幽灵|阔剑|拦/,
  battle:/矛|格挡|砍|胸甲|架住|劈/, freed:/誓言|守夜|日出|天亮/, victor:/雷光|光点|刺进/,
  escape:/船|归航|孤灯/, lost:/潮|海水|熄灭|起点|海浪/
}

const graphemes=typeof Intl.Segmenter==='function' && new Intl.Segmenter('zh',{granularity:'grapheme'})
const maxArt=7

function breakPenalty(last, next) {
  if (!next) return 0
  if (/^[，。、！？：；」』”）…!?.,\s]/.test(next) || /[「『“（]/.test(last)) return 90
  if (/[\n\r]/.test(last)) return 0
  if (/[。！？!?…」』”]/.test(last)) return 2
  return /[，、：；,;\s]/.test(last) ? 8 : 40
}

// Score the breaks together so an early short sentence cannot force a
// mid-word break or an isolated closing quote on the last panel.
function captions(text, imageCount) {
  const chars=graphemes?Array.from(graphemes.segment(text),s=>s.segment):Array.from(text)
  const n=chars.length
  if (n<30) return [text]
  const target=Math.max(26,Math.min(41,n/Math.min(imageCount || 1,maxArt)))
  const cost=[0], previous=[]
  for (let end=15;end<=n;end++) {
    const penalty=breakPenalty(chars[end-1],chars[end])
    cost[end]=Infinity
    for (let start=Math.max(0,end-50);start<=end-15;start++) {
      if (cost[start]===undefined) continue
      const score=cost[start]+penalty+(end-start-target)**2/target
      if (score<cost[end]) {cost[end]=score;previous[end]=start}
    }
  }
  const parts=[]
  for (let end=n;end>0;end=previous[end]) parts.push(chars.slice(previous[end],end).join(''))
  return parts.reverse()
}

export function planComic({text,events}) {
  if (!text?.trim()) return []
  const art=routeArt(events || [])
  const panels=captions(text,art.length).map(caption=>({art:'interlude',caption}))
  if (!art.length) return panels

  // Reserve the last shot for the outcome. Match up to six more drawings to
  // the captions without changing the order of either the events or the prose.
  panels.at(-1).art=art.pop()
  const memo=new Map()
  function align(i,j,slots) {
    if (!slots || i===art.length || j===panels.length-1) return {score:0}
    const key=[i,j,slots].join()
    if (memo.has(key)) return memo.get(key)
    const next=align(i+1,j+1,slots-1)
    const match=cues[art[i]].test(panels[j].caption)
    const distance=Math.abs(i/art.length-j/(panels.length-1))
    let best={i,j,next,score:next.score+3+(match?5:0)-distance}
    for (const alternative of [align(i+1,j,slots),align(i,j+1,slots)]) {
      if (alternative.score>best.score) best=alternative
    }
    memo.set(key,best)
    return best
  }
  for (let pair=align(0,0,maxArt-1);pair.next;pair=pair.next) panels[pair.j].art=art[pair.i]
  return panels
}
