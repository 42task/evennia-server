// Vite development server only. All prose supplied to the model comes from the
// game's vocabulary. Neither a transcript nor an edited chapter is a valid input.
import { readFile } from 'node:fs/promises'
import { chapterKind, facts } from '../src/novelEvents.js'

const closing = {
  bridge: '写到我踏上吊桥东岸便停笔，紧扣我这一次究竟怎样过桥。',
  tomb: '写到我第一次迈进公主古墓便停笔，悬着的剑还没入手。',
  ending: '照实写出我的最后选择及其余韵，让一个早先出现的细节在结尾有了新的意味。',
  lost: '写到我在最后一次失手后被潮水送回起点。不要宣告我死亡，也不要替我重新出发。'
}

const prompt = [
  '你和玩家合写海崖冒险小说《风暴海岸》。玩家决定发生了什么，你用第一人称“我”写一本书中的这一章。',
  '只写本章，严格遵守给出的行动顺序、得失和结果。前情只供呼应，不复述。没记载的经历留白，不补造行动、人物、对白、道具、因果或后续。',
  '挑一个能听见或摸到的细节开场。把最能显出这位旅人性情的一次抉择写慢些，有折返或改主意就让前后形成照应。过场从简，别逐项复述。收在具体的画面上。',
  '用简体中文，正文约240到360字，分三到五段。第一行只写一个取自本章细节的短标题，不加章号和书名号。随后每段另起一行。',
  '仅输出标题和小说正文。不要游戏术语、数值、写作说明、分析、提示、标签或排版标记。'
].join('\n')

function messages({kind, events, earlier}) {
  const describe = list => list.map(id => facts[id]).join('\n')
  return [
    {role:'system', content:prompt},
    {role:'user', content:[
      '前情（只供呼应）', describe(earlier) || '无',
      '本章事实（按时间顺序）', describe(events),
      closing[kind]
    ].join('\n')}
  ]
}

async function parseRoute(req) {
  let body = ''
  for await (const chunk of req.iterator({destroyOnReturn:false})) {
    body += chunk
    if (body.length > 4096) return
  }
  let route
  try { route = JSON.parse(body) } catch { return }
  if (!route || Object.keys(route).length !== 3) return
  const {kind, events, earlier} = route
  const known = id => typeof id === 'string' && Object.hasOwn(facts, id)
  if (typeof kind === 'string' && Object.hasOwn(closing, kind) &&
      Array.isArray(events) && events.length && events.length <= 64 && events.every(known) &&
      Array.isArray(earlier) && earlier.length <= 128 && earlier.every(known) &&
      chapterKind(events.at(-1)) === kind) return route
}

function chapter(choice) {
  const raw = choice?.message?.content
  if (typeof raw !== 'string' || (choice.finish_reason && choice.finish_reason !== 'stop')) return
  const [first, ...paragraphs] = raw.split(/\r?\n/).map(s => s.trim()).filter(Boolean)
  const title = first?.replace(/^《(.+)》$/, '$1')
  const text = paragraphs.join('\n\n')
  if (!title || title.length > 24 || !/\p{Script=Han}/u.test(title) ||
      text.length < 80 || text.length > 1000 || !text.includes('我') ||
      /[<>#*`{}]|https?:\/\/|^(标题|正文|分析|思考过程|写作思路|以下是)[：: ]/im.test(raw)) return
  return {title, text}
}

const keyFile = new URL('../../.local/deepseek.key', import.meta.url)

export function novelistPlugin(env = process.env, request = fetch, read = readFile) {
  const recent = []
  let active = 0

  async function getKey() {
    if (env.ROKID_NOVEL === '0') return ''
    try { return env.DEEPSEEK_API_KEY?.trim() || (await read(keyFile, 'utf8')).trim() }
    catch { return '' }
  }

  async function middleware(req, res) {
    function send(status, body = {}) {
      if (res.destroyed) return
      res.writeHead(status, {'Content-Type':'application/json', 'Cache-Control':'no-store'})
      res.end(JSON.stringify(body))
    }
    const {host, origin} = req.headers
    const local = (req.socket.encrypted ? 'https://' : 'http://') + host
    if (!/^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(host) ||
        !['127.0.0.1', '::1', '::ffff:127.0.0.1'].includes(req.socket.remoteAddress) ||
        (origin && origin !== local)) return send(403)
    if (req.method === 'GET' && req.url === '/status') return send(200, {enabled:Boolean(await getKey())})
    if (req.method !== 'POST' || req.url !== '/chapter') return send(404)
    if (origin !== local || req.headers['content-type'] !== 'application/json') return send(403)
    const route = await parseRoute(req).catch(() => null)
    if (!route) return send(400)
    const key = await getKey()
    if (!key) return send(503)

    // Allow a complete run's three chapters to overlap. Failed calls also count.
    const now = performance.now()
    while (recent.length && recent[0] <= now - 60_000) recent.shift()
    if (active >= 3 || recent.length >= 6) return send(429)
    recent.push(now)
    active++
    try {
      const response = await request('https://api.deepseek.com/chat/completions', {
        method:'POST', redirect:'error', signal:AbortSignal.timeout(25_000),
        headers:{'Content-Type':'application/json', Authorization:'Bearer ' + key},
        body:JSON.stringify({
          model:'deepseek-flash', thinking:{type:'disabled'}, stream:false,
          max_tokens:900, messages:messages(route)
        })
      })
      if (!response.ok) return send(502)
      const result = chapter((await response.json()).choices?.[0])
      return result ? send(200, result) : send(502)
    } catch {
      return send(502)
    } finally {
      active--
    }
  }
  return {
    name:'rokid-local-novelist',
    apply:'serve',
    configureServer(server) { server.middlewares.use('/api/novel', middleware) }
  }
}
