import test from 'node:test'
import assert from 'node:assert/strict'
import { EventEmitter } from 'node:events'
import { Readable } from 'node:stream'
import { voicePlugin } from './server.mjs'
import { finalAction, manualSignal } from './turn.js'
import { AgoraVoiceAI, AgoraVoiceAIEvents as Events, TranscriptHelperMode, TurnStatus } from 'agora-agent-client-toolkit'

const local = 'http://127.0.0.1:5173'
const commands = ['上桥', '读木牌', '爬树']
const config = {
  AGORA_APP_ID: 'a'.repeat(32), AGORA_APP_CERTIFICATE: 'b'.repeat(32),
  MINIMAX_API_KEY: 'fake-minimax', ROKID_VOICE:'1'
}

function setup(env, request = () => assert.fail('Unexpected external request')) {
  let middleware
  voicePlugin(env, request).configureServer({
    middlewares: {use:(path, fn) => { assert.equal(path, '/api/voice'); middleware = fn }}
  })
  return async (url, body, origin=local) => {
    const req = Object.assign(Readable.from(body ? [JSON.stringify(body)] : []), {
      method: body ? 'POST' : 'GET', url, socket:{remoteAddress:'127.0.0.1'},
      headers: {host: '127.0.0.1:5173', origin, 'content-type':'application/json'}
    })
    let code, data
    await middleware(req, {writeHead: n => code=n, end: text => data=JSON.parse(text)})
    return {code, data}
  }
}

test('Only local, explicitly configured menus can request credentials', async () => {
  assert.deepEqual((await setup({})('/status')).data, {enabled:false})
  assert.equal((await setup({})('/session',{commands})).code, 503)
  const call = setup(config)
  assert.deepEqual((await call('/status')).data, {enabled:true})
  assert.equal((await call('/session',{commands}, 'https://example.net')).code, 403)
  assert.equal((await call('/session',{commands:['上桥', '乱来']})).code, 400)
  for (const menu of [['攻击 幽灵','结束旅程'],['攻击 幽灵','对话 幽灵 我来换你守夜','结束旅程']]) {
    const {code,data} = await call('/session', {commands:menu})
    assert.equal(code, 200)
    await call('/leave',{id:data.id})
  }
})

test('One agent per turn, no agent token or MiniMax key sent to client', async () => {
  const sent = []
  const call = setup(config, async (url, opts) => {
    sent.push({url,opts})
    return {ok:true, json:async()=>({agent_id:'one'})}
  })
  const {data} = await call('/session',{commands})
  assert.deepEqual(Object.keys(data).sort(), ['agent','appId','channel','id','uid','userToken'])
  const id = data.id
  assert.equal((await call('/join',{id})).code, 200)
  assert.equal((await call('/join',{id})).code, 409)
  const p = JSON.parse(sent[0].opts.body).properties
  assert.match(sent[0].url, /\/cn\/api\/conversational-ai-agent\/v2\/projects\/.+\/join$/)
  assert.equal(sent[0].opts.headers.Authorization, 'agora token="' + p.token + '"')
  assert.notEqual(p.token, data.userToken)
  assert.equal(p.parameters.data_channel,'rtm')
  assert.equal(p.turn_detection.config.start_of_speech.mode, 'manual')
  assert.equal(p.turn_detection.config.end_of_speech.mode, 'manual')
  assert.deepEqual(p.asr.keywords,commands)
  assert.equal((await call('/leave',{id})).code, 200)
  assert.match(sent[1].url, /\/agents\/one\/leave$/)
  assert.equal((await call('/join',{id})).code, 404)
})

test('Actual toolkit with simulated transport waits for matching ACK and final text', async () => {
  const agent = '6789'
  const rtm = new EventEmitter()
  rtm.addEventListener = rtm.on.bind(rtm)
  rtm.removeEventListener = rtm.off.bind(rtm)
  const emit = (msg, publisher=agent) => rtm.emit('message', {publisher, message: JSON.stringify(msg)})
  let ack
  rtm.publish = async (id, msg) => { ack = {success:true, request_id:JSON.parse(msg).request_id, turn_id:42} }
  const ai = await AgoraVoiceAI.init({rtcEngine:new EventEmitter(), rtmEngine:rtm, renderMode:TranscriptHelperMode.TEXT})
  const controller = new AbortController()
  try {
    let history
    ai.on(Events.TRANSCRIPT_UPDATED, entries => history=entries)
    ai.subscribeMessage('mychannel')
    for (const kind of ['SOS','EOS']) {
      const request = manualSignal(ai, agent, 'manual'+kind, Events['USER_MANUAL_'+kind], controller.signal)
      const event_type = 'user.manual_' + kind.toLowerCase() + '.result'
      emit({event_type,payload:{...ack,success:false}},'other')
      emit({event_type,payload:{...ack,request_id:'wrong',success:false}})
      emit({event_type,payload:ack})
      assert.equal(await request,42)
    }
    const result = () => finalAction(history, agent, 42, commands, TurnStatus.END)
    emit({object:'user.transcription', turn_id:42,stream_id:1,text:'我想爬到树上',final:true})
    const answer = {object:'assistant.transcription', turn_id:42, stream_id:2, text:'爬树', turn_status:0}
    emit(answer)
    assert.equal(result(),undefined)
    emit({...answer,turn_status:1})
    assert.deepEqual(result(), {transcript:'我想爬到树上', command:'爬树'})
    emit({...answer,turn_status:1,text:'爬树，然后攻击 幽灵'})
    assert.equal(result().command,'')
    const rejected = manualSignal(ai, agent, 'manualEOS', Events.USER_MANUAL_EOS, controller.signal)
    emit({event_type:'user.manual_eos.result', payload:{...ack,success:false}})
    await assert.rejects(rejected,/拒绝/)
    const pending = manualSignal(ai, agent, 'manualSOS', Events.USER_MANUAL_SOS, controller.signal)
    controller.abort()
    await assert.rejects(pending, {name:'AbortError'})
  } finally { ai.unsubscribe(); ai.destroy() }
})
