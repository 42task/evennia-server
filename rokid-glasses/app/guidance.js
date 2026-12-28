import {tombs} from './shared/game.js'

function words(text) {
  if (typeof text!=='string' || text.length>120 || /[\r\n;；]/.test(text)) return ''
  return text.replace(/[\s，。？！、,.!?"“”‘’「」]/g,'')
}

export function guideRequest(text) {
  const q=words(text).replace(/^(?:请问|请告诉我|告诉我|请)/,'').replace(/[呀啊呢吧]$/,'')
  if (/^(?:我|我的)?(?:(?:当前|现在)的?)?目标(?:是什么|是啥)?$/.test(q) ||
      /^我?(?:下一步|接下来)我?(?:应该|该|要)?[做干](?:什么|啥)$/.test(q)) return 'goal'
  if (/^(?:能不能|可以|能)?再?(?:给我|给|来|听听|听取|回忆|重听)?(?:一点|一下|点|一个|个)?(?:提示|线索)(?:我?一下)?吗?$/.test(q) ||
      /^(?:我)?(?:现在|接下来|下一步)?(?:应该|该|要)?怎么办$/.test(q)) return 'hint'
}

// A request for advice must not spend a turn, even when ASR drops the question
// mark. Keep polite commands and explicit room speech separate.
export function isAdviceQuestion(text) {
  const q=words(text)
  if (!q || /^(?:我想)?(?:说|对大家说|发言)/.test(q) ||
      /^(?:请|能不能|可不可以|能|可以)?(?:帮我|替我|帮忙)/.test(q)) return false
  if (/选哪|选第几|走哪|进哪|哪扇门|哪座墓|哪个选项|哪条路|怎么选|怎么过桥|怎么走才安全/.test(q)) return true
  const action=/选|第[一二三四五六七八九十两0-9]|[往向][东南西北]|上桥|过桥|抓紧|扣住|向前冲|冲过去|跳跃|跳过去|等风|攀链|爬树|读木牌|进店|出店|喝茶|取武器|拿剑|看方尖碑|看碑|走密道|点燃|按按钮|移动|格挡|攻击|劈砍|刺击|守夜|逃跑|结束旅程|重新开始|这样做|这么走/.test(q)
  if (!action && !/墓|吊桥|绳索|桥索|木牌|武器|方尖碑|石阶|密道|幽灵/.test(q)) return false
  return /应该|该不该|我该|要不要|是否|会不会|能不能|可不可以|对不对|安不安全|危险不危险|有没有危险|会怎样|会怎么样|会发生什么|会有什么|有什么后果/.test(q) ||
    /(?:安全|危险|正确|对|好|行|合适|有风险|能过|能走|可以|进.{0,6}墓)的?[吗么]$/.test(q) ||
    ((action || /墓|吊桥/.test(q)) && /吗$|[^什怎]么$/.test(q))
}

// Only refer to actions in the current menu. The caller owns hint progression.
export function guidance(s,detailed=false) {
  const hint=(goal,more)=>detailed ? more : goal
  const rest=s.hp<3 && !s.tea
  switch (s.scene) {
    case 'cliff':
    case 'sign':
      if (rest) return hint('还剩'+s.hp+'颗心，可以先去客栈恢复体力。','说「爬树」，从树顶找通往客栈的小路。')
      if (!s.inn) return hint('去古堡前，可以先找个避雨的地方打听消息。','说「爬树」，登高找找河边的灯火。')
      return hint('现在要越过深渊，前往古堡。','说「上桥」，留意能稳住身体的东西。')
    case 'tree':
      return hint('循着树顶看到的灯火找客栈。','说「北」，沿小路走到客栈外。')
    case 'outside':
      if (!s.inn || rest) return hint('到客栈里歇脚，打听古堡的事。','说「进店」，掌柜正在里面。')
      return hint('从客栈回海崖，准备过桥。','说「南」，小路通往海崖。')
    case 'inn':
    case 'talk':
    case 'blade':
    case 'tea':
      if (rest) return hint('先恢复体力再动身。','说「喝茶」，可以补满三颗心。')
      if (!s.told && s.scene!=='talk') return hint('打听守卫的故事，留意掌柜提到的誓言。','说「掌柜 古堡怎么走」，记住掌柜教你的话。')
      if (!s.sword) return hint('找一件能帮你过桥的装备。','说「取武器」，留意剑鞘上的皮带。')
      return hint('装备已经齐了，可以回海崖了。','说「出店」，回到客栈外的小路。')
    case 'bridge':
      return hint('风太大，先稳住身体，别急着冲。',s.sword ? '说「扣住桥索」，用剑带固定自己。' : '说「抓紧绳索」，先抓牢右边的粗绳。')
    case 'wind':
      return hint('风一阵阵地刮，想想绳索什么时候会垂下。','说「等风停」，等绳索垂下再走。')
    case 'ledge':
      return hint('还剩'+s.hp+'颗心，找条路爬回海崖。','说「攀链」，铁链通到崖顶的古井。')
    case 'crossed':
      return hint('前往发出幽光的门楼。','说「东」，穿过门楼进入古堡。')
    case 'gate':
    case 'echo':
      if (!s.clue) return hint('先在废墟里找出辨认墓门的线索。','说「看方尖碑」，记住画像里的细节。')
      return hint('带着碑上的线索去找墓门。','说「下」，沿石阶走到墓前厅。')
    case 'carving':
      return hint('记住画像里最特别的细节。','说「看方尖碑」重听画像，记清后可以说「下」。')
    case 'hall':
      if (!s.clue) return hint('还没见过画像，先回去找方尖碑。','说「上」回到城堡一角，在那里找碑。')
      return hint('把画像里的特征和五座墓的名字对一对。','回想碑文，'+tombs[s.seal][1]+'哪座墓的名字对应这幅画？')
    case 'cell':
      if (!s.clue) return hint('先离开地牢，找回缺少的线索。','说「返回庭院」，去找方尖碑。')
      return hint('从密道返回前厅，再想想画像。','说「走密道」，回到五扇墓门前。')
    case 'tomb':
      return hint('找出石棺上方发出雷鸣的神兵。','说「取武器」，拿起古剑。')
    case 'spirit':
      if (s.told) return hint('想想掌柜说过的话，守卫也许不想再战了。','想接替守夜，可以说「对话 幽灵 我来换你守夜」。')
      return hint('决定要挑战守卫，还是带着神剑离开。','迎战说「攻击 幽灵」，离开说「结束旅程」。')
    case 'battle':
    case 'wound':
      return hint('还剩'+s.hp+'颗心，先挡住长矛，等铠甲露出破绽。','说「格挡」，让长矛撞上剑身。')
    case 'parry':
      if (s.told) return hint('守卫失去平衡，还能选择履行誓言。','说「对话 幽灵 我来换你守夜」立誓，或说「刺击 幽灵」反击。')
      return hint('抓住守卫踉跄的机会，找胸甲上的裂缝。','说「刺击 幽灵」，瞄准裂缝。')
    case 'lost':
      return hint('体力已耗尽，下一趟可以先到客栈准备。','说「重新开始」再出发，收集过的结局会保留。')
    case 'freed':
      return hint('你接替了守夜人，迎来了黎明。','说「重新开始」，下次可以试试用剑迎战。')
    case 'victor':
      return hint('你击败了幽灵，成为破雾剑士。','说「重新开始」，下次可以多听听掌柜的故事。')
    case 'escape':
      return hint('你携宝归航，古堡里仍有未解的秘密。','说「重新开始」，下次可以留下来面对守卫。')
  }
}
