import test from 'node:test'
import assert from 'node:assert/strict'
import { Readable } from 'node:stream'
import { novelistPlugin } from '../scripts/novelist.mjs'
import { facts } from '../src/novelEvents.js'

const env = {DEEPSEEK_API_KEY:'test-only'}
const bridge = {kind:'bridge', earlier:[], events:['bridge','wind','wait']}
const tomb = {kind:'tomb', earlier:bridge.events, events:['gate','carving3','hall','wrong2','passage','tomb3']}
const ending = {kind:'ending', earlier:[...tomb.earlier,...tomb.events], events:['spirit','battle','parry','victor']}
const lost = {kind:'lost', earlier:[], events:['bridge','rushFall','lost']}
const paragraphs = [
  '风一松，我的手也跟着往下一沉。那条绳索在掌心里活过来，粗糙的麻丝一根根蹭过指缝。',
  '我没急着走。上一阵风还在桥下打转，下一阵已经透过衣袖吹了进来。',
  '绳子终于垂了下来。我走到东岸，身后传来一声脆响。门楼的缝隙里透出一点蓝光。'
]
const prose = ['《绳索垂下的时候》', ...paragraphs].join('\r\n\r\n')
const modelReply = (content = prose, reason = 'stop') => Response.json({
  choices:[{finish_reason:reason, message:{content, reasoning_content:'discarded'}}]
})

// Inject both transports so the tests never access a local file or the network.
function setup(request, config = env, read = async () => '') {
  let run
  const plugin = novelistPlugin(config, request, read)
  assert.equal(plugin.apply, 'serve')
  plugin.configureServer({middlewares:{use(path, fn) {
    assert.equal(path, '/api/novel')
    run = fn
  }}})
  return async (route, headers = {}, remoteAddress = '127.0.0.1') => {
    const body = typeof route === 'string' ? route : JSON.stringify(route)
    const req = Object.assign(Readable.from(body ? [body] : []), {
      socket:{remoteAddress}, method:route ? 'POST' : 'GET', url:route ? '/chapter' : '/status',
      headers:{host:'127.0.0.1:5173', origin:'http://127.0.0.1:5173', 'content-type':'application/json', ...headers}
    })
    let code, data
    await run(req, {
      writeHead(status, headers) { code = status; assert.equal(headers['Cache-Control'], 'no-store') },
      end(text) { data = JSON.parse(text) }
    })
    return {code, data}
  }
}

test('status is local, reports availability only and honors disable and runtime configuration', async () => {
  let calls = 0
  const request = async () => { calls++ }
  const disabled = setup(request, {...env, ROKID_NOVEL:'0'})
  assert.deepEqual(await disabled(), {code:200, data:{enabled:false}})
  assert.equal((await disabled(bridge)).code, 503)
  const unavailable = setup(request, {}, async () => { throw Error('no file') })
  assert.equal((await unavailable(bridge)).code, 503)
  let file = ''
  const call = setup(request, {}, async () => file)
  assert.equal((await call()).data.enabled, false)
  file = 'local-test-key\n'
  assert.deepEqual(await call(), {code:200, data:{enabled:true}})
  assert.equal((await call(null, {}, '192.0.2.1')).code, 403)
  assert.equal(calls, 0)
})

test('rejects non-local requests and any route that could send free-form text', async () => {
  let calls = 0
  const call = setup(async () => { calls++ })
  for (const headers of [
    {host:'example.org'}, {origin:'https://example.org'}, {origin:undefined}, {'content-type':'text/plain'}
  ]) assert.equal((await call(bridge, headers)).code, 403)
  assert.equal((await call(bridge, {}, '192.0.2.3')).code, 403)
  for (const route of [
    'invalid', ' '.repeat(4097) + JSON.stringify(bridge), {kind:'bridge', events:['wait']},
    {...bridge, name:'alias'}, {...bridge, kind:'tomb'}, {...bridge, kind:'constructor'},
    {...bridge, events:[]}, {...bridge, earlier:['__proto__']}, {...bridge, earlier:[['wait']]},
    {...bridge, events:['转写文字','wait']}, {...bridge, events:Array(65).fill('wait')},
    {...bridge, earlier:Array(129).fill('inn')}
  ]) assert.equal((await call(route)).code, 400)
  assert.equal(calls, 0)
})

test('all milestones use trusted chronological facts and return just title and prose', async () => {
  const sent = []
  const call = setup(async (url, opts) => {
    sent.push({url, opts})
    return modelReply()
  })
  for (const route of [bridge, tomb, ending, lost, {...bridge, events:['bridge','strap']}]) {
    assert.deepEqual(await call(route), {
      code:200, data:{title:'绳索垂下的时候', text:paragraphs.join('\n\n')}
    })
    const {url, opts} = sent.at(-1)
    assert.equal(url, 'https://api.deepseek.com/chat/completions')
    assert.equal(opts.headers.Authorization, 'Bearer test-only')
    assert.equal(opts.redirect, 'error')
    assert.ok(opts.signal instanceof AbortSignal)
    const payload = JSON.parse(opts.body)
    assert.equal(payload.thinking.type, 'disabled')
    assert.equal(payload.stream, false)
    assert.equal(payload.messages.length, 2)
    const factsGiven = payload.messages[1].content
    assert.ok(factsGiven.includes(route.events.map(id => facts[id]).join('\n')))
    for (const id of route.earlier) assert.ok(factsGiven.includes(facts[id]))
    assert.ok(!factsGiven.includes(facts.freed))
  }
})

test('no upstream error, reasoning, truncation, markup or malformed prose reaches the player', async () => {
  const bad = [
    () => { throw Error('private failure') }, () => new Response('private failure', {status:401}),
    () => new Response('bad response'), () => modelReply(prose,'length'), () => modelReply('标题\n过短。'),
    () => modelReply('<think>...</think>\n' + prose), () => modelReply('标题：测试\n' + prose),
    () => modelReply(prose + '\n' + '太长'.repeat(501))
  ]
  for (const reply of bad) assert.deepEqual(await setup(reply)(bridge), {code:502, data:{}})
})

test('three chapters can be written at once, with a separate per-minute ceiling', async () => {
  const pending = []
  const call = setup(() => new Promise(resolve => pending.push(resolve)))
  const running = [call(bridge), call(tomb), call(ending)]
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(pending.length, 3)
  assert.equal((await call(lost)).code, 429)
  pending.forEach(resolve => resolve(modelReply()))
  assert.deepEqual((await Promise.all(running)).map(r => r.code), [200,200,200])
  const again = setup(() => modelReply())
  for (let i = 0; i < 6; i++) assert.equal((await again(bridge)).code, 200)
  assert.equal((await again(bridge)).code, 429)
})
