// Stormcoast's TavernScore uses story IDs offline and room names online.
// A room's artwork alone cannot distinguish e.g. the bridge from the coast.
const groups = {
  '01': ['inn','临河客栈'],
  '02': ['talk','blade','tea'],
  '03': ['tree','outside','老树之巅','临河客栈外'],
  '04': ['carving','echo','荒芜庭院','神殿遗迹','方尖碑'],
  '05': ['ledge','cell','崖壁石台','地下通道','漆黑地牢'],
  '06': ['gate','城堡一角','残破门楼','内城墙下'],
  '07': ['bridge','wind','crossed','深渊吊桥','吊桥中央','吊桥东岸'],
  '08': ['battle','parry','wound','幽灵来袭','幽灵踉跄'],
  '09': ['lost','spirit','古墓守卫','潮水漫过'],
  '10': ['hall','tomb','古墓','墓前厅','公主古墓','蓝鸟墓','女骑手墓','戴冠王后墓','盾牌墓','英雄墓'],
  '11': ['cliff','sign','风暴海崖','海崖木牌'],
  End07A: ['victor'], End09B: ['escape','旅途终章'], End11A: ['freed']
}
const themes = new Map()
for (const key of Object.keys(groups)) for (const scene of groups[key]) themes.set(scene,key)
export const themeFor = scene => themes.get(scene) || '11'
export const tracks = Object.keys(groups).flatMap(key=>key.startsWith('End') ? [key] : [key+'A',key+'B'])

export function createScore(player) {
  let current, wanted, timer
  const nextB = new Set()
  function change() {
    timer = undefined
    current = wanted
    if (!current || current.startsWith('End')) return player.track(current || '',false)
    const alternate = nextB.has(current)
    if (alternate) nextB.delete(current)
    else nextB.add(current)
    player.track(current+(alternate?'B':'A'))
  }
  function follow(scene) {
    const theme = scene ? themeFor(scene) : null
    if (theme===wanted) return
    wanted=theme
    if (timer!=null) clearTimeout(timer)
    if (current===wanted) return
    // As on the board, skip transient rooms when travelling quickly.
    if (!current || !wanted || wanted.startsWith('End')) change()
    else timer=setTimeout(change,550)
  }
  function close() {
    if (timer!=null) clearTimeout(timer)
    timer=current=wanted=undefined
    nextB.clear()
    player.close()
  }
  return {follow,close}
}
