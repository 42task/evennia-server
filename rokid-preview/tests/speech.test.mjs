import test from 'node:test'
import assert from 'node:assert/strict'
import {createSpeech} from '../src/speech.js'

function setup(overrides={}) {
  const sent=[],errors=[],phases=[],devices=[]
  class Speech {
    start() { devices.push(this); this.onstart() }
    stop() { this.onend() }
    abort() { this.aborted=true }
    say(text, final) {
      const alt = [{transcript:text}]
      alt.isFinal=final
      this.onresult({results:[alt]})
    }
  }
  const engine=createSpeech({Speech,setSpeech:v=>phases.push(v),onError:e=>errors.push(e),
    onSend:(...args)=>sent.push(args),...overrides})
  return {engine,devices,sent,phases,errors}
}
test('press starts one turn, final transcript waits for release and executes once',()=>{
  const {engine,sent,phases,devices}=setup()
  engine.start()
  engine.start()
  assert.equal(devices.length,1)
  const [mic]=devices
  mic.say('爬',false)
  assert.equal(phases.at(-1).words,'爬')
  mic.say('爬树',true)
  mic.onend()
  assert.deepEqual(sent,[])
  engine.release()
  engine.release()
  mic.onend()
  assert.deepEqual(sent,[['爬树']])
  assert.equal(engine.busy(),false)
})
test('cancel, stale results, partial text and blocked microphones never perform an action',()=>{
  const {engine,sent,devices,errors}=setup()
  engine.start()
  engine.cancel()
  engine.start()
  devices[0].say('上桥',true)
  devices[0].onend()
  devices[1].say('爬树',false)
  engine.release()
  assert.equal(errors.length,1)
  engine.start()
  devices[2].onerror({error:'not-allowed'})
  assert.match(errors.at(-1),/权限/)
  assert.deepEqual(sent,[])
})
test('agent turn is discarded on early release, then returns the confirmed action after release',async()=>{
  const choices=['爬树','上桥']
  const {engine,sent,phases,errors}=setup({createVoiceSession:({onStatus})=>({
    start:async commands=>{assert.deepEqual(commands,choices)},
    stop:async()=>{onStatus('爬上那棵树');return {transcript:'爬上那棵树',command:'爬树'}},
    cancel:()=>{}
  })})
  engine.start(choices)
  engine.release()
  await Promise.resolve()
  assert.equal(errors.length,1)
  assert.equal(sent.length,0)
  engine.start(choices)
  await Promise.resolve()
  assert.equal(phases.at(-1).phase,'listen')
  engine.release()
  await Promise.resolve()
  assert.deepEqual(sent,[['爬上那棵树','爬树']])
})
