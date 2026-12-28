import {tombs} from './game.js'

// The draft uses completed actions only. Missing history in a resumed game
// should cost us a detail, never give the traveller a memory they didn't earn.
function chapter(title, ...paragraphs) {
  return {title, text:paragraphs.filter(Boolean).join('\n\n')}
}

// A few distinct memories, in the order the player made them. A return to
// the bridge can happen either before or after a visit to the inn.
const coast = {
  sign:'我读到木牌上「凡铁难伤守卫」那一行，雨正沿着「伤」字往下淌。',
  tree:'爬上老树，才望见北边河岸的灯。',
  inn:'客栈里一屋子笑声。',
  talk:'我问去古堡的路，掌柜却教了我一句话。「我来换你守夜。」',
  tea:'热茶喝到一半，杯沿终于不再磕我的牙。',
  blade:'我从木桶里取了把铁剑，剑鞘上系着皮带。',
  rushFall:'我往桥上猛冲，脚下一空，摔在半崖的石台上。',
  jumpFall:'我顶风跳向对岸，摔在了半崖。',
  chain:'攀着铁链爬出古井时，手心多了一串红印。'
}

function crossing(events) {
  const strap = events.includes('strap')
  const memories = [...new Set(events)].filter(event=>Object.hasOwn(coast,event)).map(event=>coast[event])
  const approach = '闪电亮一回，吊桥就在两座海崖之间接上一回。等我把脚伸出去，对岸又没了。风从底下灌上来，吹得我满嘴都是咸的。'
  if (memories.join('').length<25) memories.push(approach)
  const pause = memories.length>4 ? memories.splice(0,Math.floor(memories.length/2)).join('') : ''
  if (!strap && !events.includes('wait')) return chapter('东岸的微光', pause, memories.join(''),
    '我把两只脚都踩到东岸的石头上，膝盖还在跟着吊桥晃。一声脆响，最后一块桥板在我身后翻了下去。我俯身望了好久，没等到它落底的声音。',
    '门楼里亮起一点幽蓝的光。雨丝一阵紧似一阵，那点光却稳稳地停在原处。')
  const rope = strap
    ? '到了桥上，我把剑带扣住桥索。桥身猛地一斜，皮带吃紧，勒得吱吱响。一路上我都在想，这把剑救了我一命，连鞘都没出。'
    : '我抓紧右手边的麻绳。风一来，它就绷得像根琴弦。等风过去，绳子软软地垂下来，只够我往前挪一步。'
  const last = strap ? '靴底刚碰到东岸，' : '那就走一步。再松，再走一步。等我踩上东岸，'
  return chapter(strap?'没出鞘的剑':'只够走一步', pause, memories.join(''), rope,
    last+'身后最后一块桥板翻了下去。我等了好久，没等到它落底的响声。门楼里亮起一点幽蓝的光。')
}

const images = [
  ['肩头的蓝鸟','我怕惊飞那只鸟，连下石阶都放轻了脚步。'],
  ['马蹄悬空的地方','我盯着那四只悬空的蹄子，替她捏了好一阵汗。'],
  ['王冠的分量','她的脖颈微微前倾。我忽然很想知道，那顶王冠究竟有多重。'],
  ['石头里的火','火舌舔上她的指节。我几乎能闻见皮革烧焦的气味。'],
  ['放下剑的人','我以为英雄的画像总该刻在举剑的那一刻。']
]

function tomb(events) {
  const door = events.find(event=>/^tomb[0-4]$/.test(event))?.at(-1)
  const [title,detail] = images[door] || ['门的另一面','']
  const seen = door!==undefined && events.includes('carving'+door)
  const memories = []
  let falls = 0
  for (const [index,event] of events.entries()) {
    if (/^wrong[0-4]$/.test(event)) {
      const name = tombs[event.at(-1)][0]
      memories.push(falls ? '试过'+name+'，我又跌回了老地方。' : '我去推'+name+'的门，脚下的石板先翻了个身。我重重摔进地牢。')
      falls++
      continue
    }
    if (events.indexOf(event)!==index) continue
    if (event==='echo') memories.push('我向庭院里喊了一声。幽灵说，他替她守了一千年的夜。风一吹，那道影子就散了。')
    if (seen && event==='carving'+door) memories.push('方尖碑上慢慢浮出一个女子的模样。'+tombs[door][1]+detail)
    if (event==='passage') memories.push('一线月光漏进树根，我循着那条密道摸回前厅。')
    if (event==='returnGate' && falls) memories.push('回到庭院，我抖落衣领里的碎石。')
  }
  const pause = memories.length>2 ? memories.splice(0,2).join('') : ''
  const memory = memories.join('')
  const hall = '五扇石门并排立着。门缝里透出来的风一样冷，贴近了听，连风声都一样。'
  const choice = door!==undefined?'我把手按在'+tombs[door][0]+'的门上。':'我把手按上石门。'
  const recognition = seen?'我认出了碑里的她。':'手心贴上去，凉意一路透进骨头。我想起外头的雨，竟有些怀念它打在脸上的感觉。'
  return chapter(title, pause, memory, (memory.length+pause.length<95?hall:'')+choice+recognition+'门向里开了。好一会儿，我才敢把全身的分量交给脚下这块石头。',
    '公主的石棺上方悬着一把古剑。我伸出手，指尖离它还差一寸，剑身里就滚过一声闷雷。')
}

function ending(events, earlier) {
  const returnTrip = events.includes('returnHall')?'我到底还是从前厅折了回来。':''
  const duel = events.includes('wound')?'我一剑劈下去，被盔甲弹开。矛尖擦过，衣袖里一热。':
    events.includes('battle')?'我举起剑，守卫的长矛已经刺到眼前。':''
  const parry = events.includes('parry')?'我横剑架住长矛。金铁交鸣，胸甲裂开一线，恰好容得下我的剑尖。':''
  const start = returnTrip+'我握住雷鸣阔剑。雷声顺着胳膊爬上来，震得牙根发麻。再抬眼，一个披甲的幽灵挡住了去路。'+duel+parry
  if (events.includes('freed')) {
    const oath = earlier.includes('talk')?'临河客栈里，掌柜教我的那句话，原来要到这里才说得出口。':'我听见自己的声音在石壁之间来回走。'
    return chapter('轮到我了', start, oath+'「我来换你守夜。」',
      '我把剑插回石座。守卫向我行了一礼，起身时，天边恰好透出细细一线金色。隔了一千年，他终于又看见了日出。',
      '我站到他刚才站的地方。原来从这里看，天亮得这样慢。')
  }
  if (events.includes('victor')) {
    const echo = earlier.includes('echo')?'我想起庭院里那句「一千年」。这么长的一段日子，散开来，只照亮了墓室一瞬。':
      '我下意识地伸出另一只手去接。有一粒光在掌心里停了停，凉得像一滴雨。'
    return chapter('一场倒着落的雨', start,
      '我朝胸甲的裂缝刺了进去。雷光透过铠甲，守卫散成千万点微光，纷纷往上飘。像一场倒着落的雨。'+echo,
      '公主的剑在我手里安静下来。这一回，我听见的是自己的心跳。')
  }
  const wake = earlier.includes('talk')?'掌柜教的那句「我来换你守夜」也跟着上了船。我把它含在嘴里，尝出了海水的苦味。':
    '我把剑横在膝上。浪头每托起一次船身，膝上就响起一声极轻的雷。'
  return chapter('回头时还有一盏灯', start,
    '我带着剑离开了古堡。船驶进外海，回头望去，整座岛只剩一道墨痕。'+wake,
    '古堡里又亮起一盏孤灯。船一沉，它就灭了。船头抬起来，它还在。后来海面平了，我却再也找不到它了。')
}

function loss(events, earlier) {
  const last = events.at(-2)
  const tide = '最后一盏灯熄了。黑暗里传来一阵潮声，由远及近。我任由海水把我托起来，送回出发的地方。'
  const regret = earlier.includes('talk')?'那句「我来换你守夜」还含在舌尖上。想说，嘴里已经全是咸的。':''
  if (last==='wound') return chapter('雷声远去',
    '我握着雷鸣阔剑迎上去，照着幽灵的胸甲劈下。剑刃弹回来的力道大得惊人。长矛擦过我的肩，过了片刻，我才觉出那一点疼。',
    '守卫的身影越来越高。我费了好大的劲才想明白，原来是自己的膝盖弯了下去。雷声也远了。'+regret, tide)
  const roots = events.includes('passage')?'我还记得树根底下那条密道，连该往哪边侧过肩膀都记得。可是这回，我找不见那线月光了。':''
  if (/^wrong[0-4]$/.test(last)) return chapter('石板之下',
    '五扇门里，我选了'+tombs[last.at(-1)][0]+'。先是一声极轻的「咔哒」。我还以为门闩松了，身子往前一倾，脚下的石板却翻了过去。',
    '坠下去的那一刻，五道门楣一齐向后仰去。我伸出手想攀住什么，指缝间只有一股又湿又凉的风。'+roots, tide)
  if (last!=='jumpFall' && last!=='rushFall') return chapter('潮声',
    '先是手指，再是脚尖。寒意从四面八方慢慢拢过来。我还想往前走，眼前的光却越缩越小，缩到最后，只剩一粒针尖那么大。',
    '我想起海崖边的风。它刮起来的时候，人得低着头才能往前挪。要能再听一次那阵风，我一定会抬起头来。', tide)
  const leap = last==='jumpFall'?'我松开绳子，顶着风朝对岸一跃。':'我迎着风往前冲，想一口气跑完这座桥。'
  const chain = events.includes('chain')?'跌回石台时，我下意识地握紧手，手心里还留着上回攀铁链的印子。':''
  return chapter('风从脚下吹来',
    leap+'有那么一小会儿，我当真觉得自己快到了。直到看见脚下空荡荡的，桥板在头顶上翻飞。',
    '海崖在我身旁飞快地往上长。我看见了石头缝里的细草，一蓬又一蓬，根扎得那么深，风怎么吹也吹不走。'+chain, tide)
}

export function novelDraft(kind, events, earlier = []) {
  switch (kind) {
    case 'bridge': return crossing(events)
    case 'tomb': return tomb(events)
    case 'ending': return ending(events, earlier)
    case 'lost': return loss(events, earlier)
    default: throw new Error('未知的章节类型')
  }
}
