import assert from 'node:assert/strict'
import test from 'node:test'
import {localVoice,narrator} from '../src/narration.js'
import {linesFor} from '../scripts/narrator.mjs'
import {initial, view} from '../src/game.js'
const s=initial([],0)
const voices=[{lang:'zh-CN',localService:false},{lang:'en-US',localService:true},{lang:'zh_CN',localService:true}]
test('voice must be local and Chinese, new lines interrupt the previous line',()=>{
  assert.equal(localVoice(voices),voices[2])
  assert.equal(localVoice(voices.slice(0,2)),undefined)
  const calls=[]
  const n=narrator({synth:{getVoices:()=>voices,speak:u=>calls.push(u.voice.lang),cancel:()=>calls.push('stop')},Utterance:class{}})
  n.read(s,view(s))
  n.read(s,view(s))
  n.stop()
  assert.deepEqual(calls,['zh_CN','stop','zh_CN','stop'])
})
test('macOS fallback renders known scene text only and can be interrupted',()=>{
  const calls=[]
  const n=narrator({createAudio:url=>({play:async()=>calls.push(linesFor(url)),pause:()=>calls.push('stop')}),mac:true})
  n.read(s,view(s))
  n.stop()
  assert.deepEqual(calls,[view(s).place+'。'+view(s).lines.join(''),'stop'])
  assert.equal(linesFor('/hello.0.0.0.0'),null)
  assert.equal(linesFor('/cliff.5.0.0.0'),null)
})
