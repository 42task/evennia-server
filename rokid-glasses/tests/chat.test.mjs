import test from 'node:test'
import assert from 'node:assert/strict'
import {setImmediate as tick} from 'node:timers/promises'
import {createChat} from '../app/chat.js'

const a='sc_'+'a'.repeat(32), b='sc_'+'b'.repeat(32)
const grant=channel=>({channel,uid:91,token:'qa.test.only',baseURL:'https://ap-webrtc-whip.ap.sd-rtn.com',ttl:120})
function setup(t,ticket=async key=>grant(key),delay) {
  const channels=[],tracks=[]
  t.mock.timers.enable({apis:['setTimeout']})
  const host={
    WHIPSession:class {
      constructor(url,options) {
        this.url=url;this.options=options;channels.push(this)
        this.peerConnection={addEventListener(){},addTransceiver(track){assert.equal(track.enabled,false)}}
      }
      async connect(){}
      async waitForConnection(){}
      close(){this.closed=true}
    },
    AudioContext:class {resume(){} close(){}},
    navigator:{mediaDevices:{async getUserMedia(){
      const track={enabled:true,stop(){this.stopped=true}}
      tracks.push(track)
      if (delay) await delay
      return {getTracks:()=>[track],getAudioTracks:()=>[track]}
    }}}
  }
  const chat=createChat({host,ticket,notify(){}})
  t.after(()=>chat.close())
  return {chat,channels,tracks}
}
test('room chat is opt-in, always starts muted and never carries speech across places',async t=>{
  const {chat,channels,tracks}=setup(t)
  chat.setRoom(a)
  assert.equal(tracks.length,0)
  assert.equal(chat.talk(),false)
  await chat.join()
  assert.equal(chat.state().phase,'ready')
  assert.equal(tracks[0].enabled,false)
  assert.equal(await channels[0].options.authorization(),'Bearer qa.test.only')
  assert.ok(channels[0].url.endsWith('/pub/'+a+'?stringuid=aiui-91&Uid=91&duplex=true'))
  chat.talk();assert.ok(tracks[0].enabled)
  chat.mute();assert.ok(!tracks[0].enabled)
  chat.talk()
  chat.setRoom(b)
  assert.ok(!tracks[0].enabled && tracks[0].stopped && channels[0].closed)
  await tick()
  assert.equal(tracks[1].enabled,false)
  chat.talk()
  t.mock.timers.tick(20001)
  assert.equal(tracks[1].enabled,false)
  chat.setRoom(null)
  assert.equal(chat.state().phase,'paused')
  assert.equal(tracks[1].stopped,true)
  chat.setRoom(a)
  await tick()
  chat.talk()
  t.mock.timers.tick(90001)
  await tick()
  assert.ok(tracks[2].stopped && !tracks[3].enabled)
  chat.close()
  assert.ok(tracks[3].stopped)
})
test('expired room grants or an unconfigured gateway cannot start microphone capture',async t=>{
  for (const ticket of [async()=>grant(b),async()=>{throw {status:503}},async()=>({...grant(a),baseURL:'https://other.invalid'})]){
    const {chat,tracks}=setup(t,ticket)
    chat.setRoom(a);await chat.join()
    assert.equal(chat.state().phase,'error')
    assert.equal(tracks.length,0)
    t.mock.timers.reset()
  }
})
test('a late microphone grant after leaving is immediately released',async t=>{
  let done
  const delay=new Promise(r=>{done=r})
  const {chat,channels,tracks}=setup(t,undefined,delay)
  chat.setRoom(a)
  const pending=chat.join()
  await tick()
  chat.close()
  done()
  await pending
  assert.ok(tracks[0].stopped && channels[0].closed)
  assert.equal(chat.state().phase,'off')
})
