// The browser and local writer share a closed vocabulary. Only resolved game
// actions are eligible, never a speech transcript, nickname or free-form text.
import {tombs} from './game.js'

export const facts = {
  sign:'雨水冲开木牌上的泥，读到「凡铁难伤守卫，神兵长眠墓中」。',
  tree:'爬上老树，在湿枝间发现往北的小路和河边亮灯的窗。',
  north:'沿北边小路抵达临河客栈外。', inn:'走进临河客栈，掌柜推来一杯热茶。',
  talk:'向掌柜打听古堡。他叮嘱记住碑上的人，遇到守卫可以说「我来换你守夜」。',
  blade:'从客栈木桶里抽出铁剑，剑鞘有条结实的皮带。',
  tea:'喝下热茶，手指回暖，体力恢复。', leave:'离开客栈。', south:'沿小路向南回到海崖。',
  bridge:'踏上深渊吊桥，狂风掀起桥板。', wind:'抓住右侧绳索，发现风过时绳索会短暂垂下。',
  rushFall:'试图一口气冲过桥，跌到崖壁石台上，受了伤。',
  jumpFall:'顶风跳向对岸，跌到崖壁石台上，受了伤。', chain:'顺铁链攀回崖顶古井。', back:'退回风暴海崖。',
  strap:'用铁剑鞘上的皮带扣住桥索，抵达东岸。最后一块桥板坠下，门楼透出幽蓝的光。',
  wait:'等绳索垂下才走，抵达东岸。最后一块桥板坠下，门楼透出幽蓝的光。',
  gate:'穿过门楼，废墟中的方尖碑忽明忽暗。', echo:'在庭院呼唤幽灵，听见「我替她守了一千年的夜」。',
  hall:'走下石阶，墓前厅有五道门。', returnGate:'回到庭院。', passage:'从地牢的树根密道返回墓前厅。',
  returnHall:'离开公主古墓，折回墓前厅。',
  spirit:'从石棺上方取出雷鸣阔剑，幽灵拦住去路。',
  battle:'举剑迎战，幽灵以长矛直刺胸口。', wound:'冒险劈砍，被铠甲弹开，长矛擦伤肩膀。',
  parry:'架剑格挡长矛，幽灵的胸甲露出裂缝。',
  freed:'我说「换我来守夜」，把剑插回石座。幽灵行礼，千年来第一次迎来日出。',
  victor:'我刺向胸甲的裂缝，雷光贯穿铠甲，幽灵化为光点，公主的剑认我为主。',
  escape:'带着神剑乘船离开，回头只见古堡亮起一盏孤灯。没有击败或解救幽灵。',
  lost:'力气耗尽，最后一盏灯熄灭，海浪把我送回出发地。这趟旅程结束。'
}
tombs.forEach(([door, image], i)=>{
  facts['carving'+i]='方尖碑上显出女子的画像。'+image
  facts['wrong'+i]='推开'+door+'，石板翻转，摔进地牢受了伤。'
  facts['tomb'+i]='选中'+door+'，进入公主古墓。古剑悬在石棺上方，伸出手，剑身传来低沉的雷鸣。尚未取剑。'
})

export function chapterKind(event) {
  if (event==='wait' || event==='strap') return 'bridge'
  if (/^tomb[0-4]$/.test(event)) return 'tomb'
  if (['escape','freed','victor'].includes(event)) return 'ending'
  return event==='lost' ? 'lost' : ''
}

const commands = {
  '读木牌':'sign', '爬树':'tree', '北':'north', '进店':'inn', '掌柜 古堡怎么走':'talk',
  '喝茶':'tea', '出店':'leave', '南':'south', '上桥':'bridge', '抓紧绳索':'wind',
  '向前冲':'rushFall', '跳跃':'jumpFall', '攀链':'chain', '返回海崖':'back',
  '扣住桥索':'strap', '等风停':'wait', '东':'gate', '对话 幽灵 你是谁':'echo',
  '下':'hall', '返回庭院':'returnGate', '上':'returnGate', '走密道':'passage', '返回前厅':'returnHall',
  '攻击 幽灵':'battle', '劈砍 幽灵':'wound', '格挡':'parry', '刺击 幽灵':'victor',
  '对话 幽灵 我来换你守夜':'freed', '结束旅程':'escape'
}

export function eventFor({cmd,from,to}, seal) {
  if (cmd==='取武器') return from==='临河客栈'?'blade':'spirit'
  if (cmd==='看方尖碑') return 'carving'+seal
  const door=tombs.findIndex(([label])=>label===cmd)
  if (door>=0) return (to==='公主古墓'?'tomb':'wrong')+door
  return Object.hasOwn(commands,cmd) ? commands[cmd] : ''
}
