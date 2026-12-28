// Browser adaptation of mygame/world/story_zh.py. Commands belong to a scene,
// never to unrestricted model output. The reducer has no I/O or timers.
export const tombs = [
  ['蓝鸟墓', '一只蓝鸟落在她的肩上。', '蓝鸟 青鸟 小鸟'],
  ['女骑手墓', '她策马跃过了断崖。', '骑手 骑马 骑着马 骏马 女骑士'],
  ['戴冠王后墓', '她戴上了镶着宝石的王冠。', '王后 王冠 皇冠 女王 皇后'],
  ['盾牌墓', '她高举着燃烧的盾牌。', '盾牌 火盾 盾'],
  ['英雄墓', '白发的英雄放下了她的剑。', '英雄 白发 白头发 勇士'],
]

export const endings = { freed:'守夜人的黎明', victor:'破雾剑士', escape:'携宝归航' }

export function initial(previous = [], seed = Math.random()) {
  return { scene:'cliff', hp:3, steps:0, pick:0, seal:Math.floor(seed * 5),
    sign:false, tea:false, sword:false, clue:false, relic:false, inn:false, told:false,
    endings:previous, log:[] }
}

const route = (title, command, to, words, changes) => ({title, command, to, words, changes})
const bridge = route('踏上吊桥','上桥','bridge','吊桥 过桥 上桥 走桥 向东 往东 对岸 走到桥 去桥 东边 到城堡 去古堡')
const tree = route('爬上老树','爬树','tree','爬树 爬上树 老树 大树 古树 树上 树顶 爬上去 树梢 上树 那棵树')
const sign = route('读一读木牌','读木牌','sign','看牌 木牌 标牌 路牌 告示 牌子 看板 指示牌 读牌', {sign:true})
const back = route('返回海崖','返回海崖','cliff','回去 往回 回来 回到海崖 返回岸边 原路 返回 退回')
const north = route('沿北边小路走','北','outside','北 小路 去客栈 旅店 过去 炊烟 灯火')
const inn = route('走进客栈','进店','inn','客栈 旅馆 进门 进去 进来 进屋 进店 找掌柜 进客店',{inn:true})
const talk = route('向掌柜打听古堡','掌柜 古堡怎么走','talk','掌柜 店主 老板 询问 打听 问问 问路 交谈 聊聊 对话 古堡',{told:true})
const blade = route('从桶里取剑','取武器','blade','拿剑 武器 木桶 短剑 铁剑 桶里 拿一把剑 取剑',{sword:true})
const tea = route('喝杯热茶','喝茶','tea','茶 喝水 休息 补血 恢复 回血 歇歇',{hp:3,tea:true})
const leave = route('离开客栈','出店','outside','出门 出去 离开 返回 走出 出店 回去')
const toGate = route('穿过残破门楼','东','gate','门楼 东 古堡 城堡 进门 进去 前进')
const read = route('查看方尖碑','看方尖碑','carving','石碑 方尖碑 刻痕 碑文 图案 碑上 石柱',{clue:true})
const hall = route('走下石阶','下','hall','石阶 台阶 下面 下楼 下去 神殿 前厅 墓门 地下室 进墓 进去')
const fight = route('举剑迎战','攻击 幽灵','battle','迎战 攻击 出剑 战斗 进攻 打他 消灭 幽灵决斗')
const rescue = route('念出碑上的誓言','对话 幽灵 我来换你守夜','freed','誓言 换你守夜 解脱 呼唤 对话 誓约 念出 守夜')
const flee = route('带着神剑离开','结束旅程','escape','撤退 逃跑 带走 离开 回家 带着剑 携宝 结束旅程')
const replay = route('再次启程','重新开始','new','重开 再来一次 再来一局 再玩一次 重新开始 再次启程')
const item = route('取出雷鸣阔剑','取武器','spirit','雷鸣 神兵 武器 取剑 拿剑 拔剑 出剑 拿走 宝剑 神剑 阔剑',{relic:true})

const loss = {hurt:true}

export function view(s) {
  const screen = (place, line1, line2, actions, art='cliff') => ({
    place, lines:[line1, line2], actions:actions.filter(Boolean), art
  })
  const lodging = (a,b) => screen('临河客栈',a,b,[
    s.scene !== 'talk' && talk, !s.sword && blade, !s.tea && tea, leave
  ],'inn')
  const ghostActions = [fight, s.told && rescue, flee]
  const retry = route('回到墓前厅','走密道','hall','回去 密道 重试 再试 返回 树根 推开 前厅')
  switch(s.scene) {
    case 'cliff': return screen('风暴海崖','闪电划破夜空，远处的古堡若隐若现。','一座吊桥在风中摇晃，树下立着木牌。',[bridge,sign,tree])
    case 'sign': return screen('海崖木牌','雨水冲去了泥沙，露出两行刻字。','「凡铁难伤守卫，神兵长眠墓中。」',[tree,bridge,back])
    case 'tree': return screen('老树之巅','拨开湿漉漉的枝叶，你发现一条小路。','往北望去，河边有一扇亮着灯的窗。',[north,bridge,back])
    case 'outside': return screen('临河客栈外','一块旧招牌在风中吱呀作响。','店里传来笑声，朝南的小路通往海崖。',[inn,route('向南返回海崖','南','cliff','回去 海崖 南 回头 离开')])
    case 'inn': return lodging('掌柜把一杯热茶推到你面前。','「来避雨，还是要去古堡找那把剑？」')
    case 'talk': return lodging('「记住碑上的人，选她的墓门。','遇见守卫，就说我来换你守夜。」')
    case 'blade': return lodging('你从木桶里抽出一柄沉甸甸的铁剑。','剑鞘上的皮带很结实，能系在桥索上。')
    case 'tea': return lodging('热茶让你的手指恢复了知觉。','体力已回满，屋外的雨还没停。')
    case 'bridge': return screen('深渊吊桥','狂风掀起脚下的木板，桥身猛地一斜。',s.sword?'手里的剑带刚好能够套住桥索。':'右侧悬着一根绷紧的粗绳。',[
      route('一口气冲过去','向前冲','ledge','跑 冲过去 快速 冲刺 冲过桥 加速 快走 直接过去',loss),
      route('抓紧右侧绳索','抓紧绳索','wind','抓 绳索 抓牢 握紧 扶住 拉住 右边 右侧 绳子 稳住 攥紧'),
      s.sword ? route('用剑带扣住桥索','扣住桥索','crossed','剑带 皮带 剑鞘 扣住 套住 系住 固定'): back])
    case 'wind': return screen('吊桥中央','你稳住了身子。桥板上一阵白雾掠过。','每阵风过去，绳索都会短暂垂下。',[
      route('等绳索垂下再走','等风停','crossed','等 停下 垂下 风停 静止 放松 慢一点 稍后'),
      route('顶风跳向对岸','跳跃','ledge','跳 顶风 飞跃 跃过',loss),back])
    case 'ledge': return screen('崖壁石台','你跌落在崖壁的石台上，失去一颗心。','洞里垂着一条铁链，直通崖顶的古井。',[
      route('顺着铁链爬回去','攀链','cliff','攀 铁链 链子 回去 爬上去 古井 钻洞 回海崖')])
    case 'crossed': return screen('吊桥东岸','最后一块桥板在你身后坠入深渊。','门楼里亮起一道幽蓝的光。',[toGate])
    case 'gate': return screen('城堡一角','方尖碑立在废墟中央，碑面忽明忽暗。','一排石阶向下，通往公主的墓室。',[
      read, hall, route('呼唤幽灵','对话 幽灵 你是谁','echo','呼唤 叫喊 幽灵 守卫 对话 喊话')],'castle')
    case 'echo': return screen('荒芜庭院','「我替她守了一千年的夜。」','幽灵的身影消散，只留下风声。',[read,hall],'castle')
    case 'carving': return screen('方尖碑','石碑上浮现出一幅女子的画像。',tombs[s.seal][1],[
      hall,route('再看一次图案','看方尖碑','carving','再看 画像 图案 石碑 方尖碑'),
      route('返回庭院','返回庭院','gate','回去 返回 庭院')],'castle')
    case 'hall': return screen('墓前厅','五扇石门一字排开，只有一扇通往古墓。',s.clue?'哪扇门与碑上的女子有关？':'身后石阶旁刻着「先去看碑」。',[
      ...tombs.map(([label,,words],i)=>route(label,label,s.clue && s.seal===i?'tomb':'cell',words,s.clue && s.seal===i?undefined:loss)),
      route('返回方尖碑','上','gate','回去 回到 返回 石碑 方尖碑 重看 上楼')],'tomb')
    case 'cell': return screen('漆黑地牢','石板翻转，你摔进地牢，失去一颗心。','月光从树根后的密道透进来。',[
      retry,route('回去看碑','返回庭院','gate','看碑 石碑 方尖碑 庭院')],'tomb')
    case 'tomb': return screen('公主古墓','门开了。石棺上方悬着一把古剑。','你伸出手，剑身传来低沉的雷鸣。',[item,route('返回前厅','返回前厅','hall','回去 返回 前厅')],'tomb')
    case 'spirit': return screen('古墓守卫','你握住雷鸣阔剑，幽灵挡在身前。',s.told?'掌柜说过，有人接替守夜，他便自由。':'「拿起她的剑，就得过我这一关。」',ghostActions,'tomb')
    case 'battle': return screen('幽灵来袭','幽灵高举长矛，直刺你的胸口！','它的盔甲严丝合缝，先让它露出破绽。',[
      route('挥剑劈砍','劈砍 幽灵','wound','劈砍 挥剑 攻击 砍 刺 斩',loss),
      route('架剑格挡','格挡','parry','格挡 防御 挡 架剑 招架 防守'),
      flee],'tomb')
    case 'wound': return screen('幽灵来袭','剑刃被弹开，你被长矛擦伤。','失去一颗心。先挡住它的攻击！',[
      route('格挡长矛','格挡','parry','格挡 防御 挡 架剑 招架 防守'), flee],'tomb')
    case 'parry': return screen('幽灵踉跄','双刃相击，幽灵的胸甲裂开一道缝。','剑尖随着雷声亮了起来。',[
      route('刺向裂缝','刺击 幽灵','victor','刺 裂缝 进攻 攻击 反击 出剑'), s.told && rescue, flee],'tomb')
    case 'lost': return screen('潮水漫过','最后一盏灯熄灭了。','海浪把你送回出发的地方。',[replay])
    case 'freed': return screen(endings.freed,'「换我来守夜。」你把剑插回石座。','幽灵向你行礼，千年来第一次迎来日出。',[replay],'castle')
    case 'victor': return screen(endings.victor,'雷光贯穿铠甲，幽灵化作漫天光点。','公主的剑选中了新主人。',[replay],'castle')
    case 'escape': return screen(endings.escape,'你带着神兵乘船远去。','身后的古堡里，又亮起一盏孤灯。',[replay])
    default: throw new Error('未知地点')
  }
}

export function input(s, key) {
  const screen = view(s)
  const count = screen.actions.length
  if (key === 'next' || key === 'prev') {
    return {...s, pick:(s.pick + (key==='next'?1:-1) + count) % count}
  }
  if (key !== 'ok') return s
  const action = screen.actions[s.pick]
  if (action.to === 'new') return initial(s.endings)
  const changes = action.changes?.hurt ? {hp:s.hp-1} : action.changes
  const next = {...s, ...changes, steps:s.steps+1, scene:changes?.hp===0?'lost':action.to, pick:0}
  if (endings[next.scene] && !s.endings.includes(next.scene)) next.endings = [...s.endings,next.scene]
  next.log = [...s.log.slice(-19), {from:screen.place,cmd:action.command,to:view(next).place}]
  return next
}

export function valid(s) {
  if (!s || !Number.isInteger(s.hp) || s.hp < 0 || s.hp > 3 || (s.hp===0)!==(s.scene==='lost') ||
      !Number.isInteger(s.seal) || s.seal < 0 || s.seal >= 5 ||
      !Number.isSafeInteger(s.steps) || s.steps < 0 || !Number.isInteger(s.pick) || s.pick < 0 ||
      !['sign','tea','sword','clue','relic','inn','told'].every(k=>typeof s[k]==='boolean') ||
      !Array.isArray(s.endings) || s.endings.length > 3 || !s.endings.every(k=>Object.hasOwn(endings,k)) ||
      !Array.isArray(s.log) || s.log.length > 20 ||
      !s.log.every(e=>e && [e.from,e.cmd,e.to].every(t=>typeof t==='string'&&t.length<24))) return false
  try {return s.pick < view(s).actions.length} catch {return false}
}

export function weapon(s) {
  return s.relic?'雷鸣阔剑':s.sword?'铁剑':'徒手'
}
