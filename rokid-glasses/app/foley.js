// One contact per turn leaves space for narration. Rotate each BoardSounds
// bank independently so repeated actions do not always sound identical.
const banks = {
  grass:['grass1','grass2','grass3'], wood:['wood1','wood2','wood3'],
  stone:['stone1','stone2','stone3'], stoneRun:['stone4','stone5','stone6'],
  door:['door','door2','door3'], drink:['drink','drink2','drink3'],
  climb:['climb','climb2','climb3'], swing:['swing','swing2','swing3'],
  hit:['hit','hit2','hit3'], block:['block','block2','block3'],
  hurt:['hurt','hurt2'], leap:['leap','leap2']
}
export const effects = [
  ...Object.values(banks).flat(), 'arrive','leave','interact','pickup','draw','latch','gate','magic','jump'
]

// TombMemory identifies the chosen seal, independent of the random solution.
const seals = {蓝鸟墓:'pickup',女骑手墓:'stoneRun',戴冠王后墓:'magic',盾牌墓:'block',英雄墓:'draw'}
const scenes = {
  cliff:'grass', sign:'interact', tree:'climb', outside:'grass', inn:'door', blade:'draw', tea:'drink',
  bridge:'wood', wind:'latch', ledge:'jump', crossed:'wood', gate:'stone', echo:'magic', carving:'interact',
  hall:'stone', spirit:'pickup', battle:'swing', parry:'block', victor:'hit', freed:'magic', escape:'leave'
}
const places = {
  风暴海崖:'grass', 临河客栈外:'grass', 临河客栈:'door', 深渊吊桥:'wood', 崖壁石台:'jump',
  地下通道:'stone', 漆黑地牢:'gate', 残破门楼:'stone', 内城墙下:'stone', 城堡一角:'stone',
  荒芜庭院:'stone', 神殿遗迹:'stone', 墓前厅:'stone', 古墓:'gate', 旅途终章:'leave'
}
const stationary = {
  爬树:'climb', 格挡:'block', '劈砍 幽灵':'swing', '刺击 幽灵':'hit', 按按钮:'latch',
  '点燃 木片':'magic', 摸索:'interact', '读 木牌':'interact', '看 古井':'interact',
  '看 掌柜':'interact', '看 武器桶':'interact', '看 石棺':'interact', '看 方尖碑':'interact', '看 墙':'interact'
}

export function createFoley(play) {
  const counts = {}
  function cue(name) {
    const bank = banks[name]
    if (!bank) return play(name)
    const index = counts[name] || 0
    counts[name] = (index+1) % bank.length
    play(bank[index])
  }
  function story(before,action,after) {
    const key = action.command
    if (action.to==='new') return
    if (after.scene==='lost') return cue('hurt')
    if (Object.hasOwn(seals,key)) return cue(seals[key])
    if (key==='跳跃') return cue('leap')
    if (key==='攀链') return cue('climb')
    if (key==='出店') return cue('door')
    if (key==='扣住桥索' || key==='走密道') return cue('latch')
    if (after.hp<before.hp && after.scene!=='ledge') return cue('hurt')
    if (Object.hasOwn(scenes,after.scene)) cue(scenes[after.scene])
  }
  function room(before,after) {
    if (!before || !after) return
    if (before.place!==after.place) {
      if (before.place==='临河客栈' && after.place==='临河客栈外') return cue('door')
      if (before.place==='地下通道' && after.place==='风暴海崖') return cue('climb')
      return cue(Object.hasOwn(places,after.place) ? places[after.place] : 'arrive')
    }
    const weapon = after.weapon
    if (weapon!==before.weapon && typeof weapon==='string' && weapon && weapon!=='徒手' && weapon!=='无')
      return cue(after.place==='古墓' ? 'pickup' : 'draw')
    if (Number.isFinite(before.hp) && Number.isFinite(after.hp) && after.hp<before.hp) return cue('hurt')
    if (before.players && after.players) {
      if (after.players.length>before.players.length) cue('arrive')
      if (after.players.length<before.players.length) cue('leave')
    }
  }
  // Only acknowledged, in-place commands. Movement and equipment come from
  // snapshots, never guesses based on chat, a raw transcript or a preview.
  function command(text) {
    if (typeof text!=='string') return
    if (Object.hasOwn(stationary,text)) cue(stationary[text])
    else if (/^移动 (?:[红蓝]根 [左右]|[黄绿]根 [上下])$/.test(text)) cue('latch')
  }
  return {story,room,command}
}
