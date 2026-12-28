// Use the same order as the action selector. Labels from narration or other
// players' messages are never a source of commands.
function numbered(labels) {
  return labels.map((label,i) => '第'+(i+1)+'项，'+label+'。').join('')
}

export function storyOperations(screen) {
  const commands=screen.actions.map(action=>action.command)
  return '你在'+screen.place+'。可以直接说操作或序号。'+numbered(commands)
}

export function roomOperations(labels, place, roomCount, commonCount) {
  if (!place) return '可选行动。'+numbered(labels)
  const localStart=roomCount+commonCount
  const warning=place.includes('吊桥') ? '注意，在吊桥上说“看”可能会跌落。' : ''
  const here=roomCount ? '可以直接说操作或序号。'+numbered(labels.slice(0,roomCount)) : ''
  // Keep the repeated part short. The names themselves work as commands.
  return '你在'+place+'。'+here+warning+
    '通用操作，'+labels.slice(roomCount,localStart).join('、')+'。'+
    '本机操作，'+labels.slice(localStart).join('、')+'。'
}

function clean(text) {
  return text.trim().toLowerCase().replace(/[\s，。？！、,.!?"“”‘’「」]/g, '')
}

function asksForOptions(request) {
  const question=request.replace(/^(?:请问|(?:麻烦|请)?告诉我|请)/,'').replace(/[呢啊呀吧]$/,'')
  if (/^(?:听|读|朗读)(?:一下)?(?:选项|操作|指令)$/.test(question)) return true
  // “我现在能…” and “我可以在这里…” refer to the same live menu.
  const words=question.replace(/(?:现在|当前|在?(?:这里|这儿|这个房间|这个地方|这个场景))/g,'')
  return /^我?(?:还?能|还?可以)?(?:做点?些?(?:什么|啥)|干(?:什么|啥|嘛|吗))$/.test(words) ||
    /^我?(?:还?能|还?可以)?(?:有|用|说|执行|进行)?(?:哪些|什么|啥)(?:可用的?|标准的?)?(?:操作|动作|行动|指令|命令|选项)$/.test(words)
}

// Recognize these from the player's final transcript, independently of
// the current selection. A control or a veto must never become a world action.
export function voiceControl(text) {
  const phrase=clean(text)
  if (!phrase || phrase.length>80 || /[;；\r\n]/.test(text)) return 'reject'
  if (/取消|算了|不发了|别发了|^(请)?(等等|停一下|停止朗读|停止播放)$/.test(phrase)) return 'cancel'
  // Preserve ordinary polite requests such as “能不能帮我看看木牌”.
  const request=phrase.replace(/能不能|可不可以/g,'').replace(/^(我)?还是/,'')
  if (/先.+再|顺便|然后|接着|随后|同时|并|等等|或者|还是|别(?!人)|不|勿|拒绝|放弃/.test(request)) return 'reject'
  if (/^(请)?(再说一遍|重复一遍|重听|再读一遍|我在哪里|我在哪)(吧|呢)?$/.test(request)) return 'scene'
  if (asksForOptions(request)) return 'options'
  if (/(?:做|干)(?:点|些)?(?:什么|啥|嘛)|哪些(?:标准|可用)?(?:操作|动作|行动|指令|命令|选项)/.test(request)) return 'reject'
}

function ordinal(n) {
  const digits='一二三四五六七八九'
  const tens=Math.floor(n/10)
  return (tens>1 ? digits[tens-1] : '') + (tens ? '十' : '') + (digits[n%10-1] || '')
}

export function menuChoice(text, labels) {
  const words=text.replace(/[\s，。？！、,.!?"“”‘’「」]/g,'')
    .replace(/^(?:能不能|可不可以|麻烦|请)?(?:帮我|我想要?|我要)?/,'').replace(/吧$/,'')
  const number=words.match(/^(?:我选|选择|选|走|就选)?第([一二三四五六七八九十\d]+)(?:个选项|个|项|道门|扇门)?$/)
  if (number) return labels.find((_,i)=>number[1]===String(i+1) || number[1]===ordinal(i+1))
  return labels.find(label=>label.replace(/ /g,'')===words)
}
