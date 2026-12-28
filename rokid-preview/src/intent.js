// Local demo. Only resolve a single, currently available choice. Never execute
// an arbitrary string as an Evennia command or store the original transcript.
function clean(text) {
  return text.trim().toLowerCase().replace(/[\s，。？！、,.!?"“”‘’「」]/g, '')
}
export function resolve(text, actions) {
  const phrase=clean(text)
  if (!phrase || phrase.length > 80 || /[;；\n]/.test(text) ||
      /先.+再|顺便|不(?:要|想|打算|能|可以|上|碰|看|进|去|往|拿|喝|该|读|用|爬|走)|算了|取消|等等|然后|接着|别|或者|还是/.test(phrase)) return null
  if (/^(打开|查看|看看|看一?下|我想看|我的)?(冒险)?(背包|状态|手记|日志|装备|玩家信息)$/.test(phrase)) return 'journal'
  if (/背包|日志|状态|手记|装备|玩家信息/.test(phrase)) return null
  if (/^(怎么玩|帮助|提示|怎么操作|游戏说明|玩法)$/.test(phrase)) return 'help'
  const ordinal = phrase.match(/^(?:我选|选择|选|走|我要|就选)?第([一二三四五六1-6])(?:个|项|道门|扇门|个选项|个吧)?$/)
  if (ordinal) {
    const i = '一二三四五六123456'.indexOf(ordinal[1]) % 6
    return actions[i] ? i : null
  }
  const request = phrase.replace(/^(请帮我|我想要|我想|我要|帮我|请)/,'')
  const direct = actions.findIndex(a => [a.title, a.command].some(label=>clean(label) === request))
  if (direct >= 0) return direct
  const matches = actions.flatMap((a,i)=>{
    const aliases = [...a.words.split(' '),a.title,a.command].map(clean)
    return aliases.some(w=>w && phrase.includes(w)) ? [i] : []
  })
  return matches.length === 1 ? matches[0] : null
}
