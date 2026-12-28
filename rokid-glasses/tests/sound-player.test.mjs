import test from 'node:test'
import assert from 'node:assert/strict'
import {createSoundPlayer} from '../app/sound-player.js'

function device(t) {
  const players=[]
  const original=Object.getOwnPropertyDescriptor(globalThis,'AudioPlayer')
  globalThis.AudioPlayer=class {
    plays=[]
    pauses=0
    stops=0
    destroys=0
    constructor(){ players.push(this) }
    onCanplay(fn){ this.ready=fn }
    onEnded(fn){ this.ended=fn }
    onError(fn){ this.fail=fn }
    set src(path){ this.path=path; this.volume=1 }
    play(){ this.plays.push(this.volume); return this.result }
    pause(){ this.pauses++ }
    stop(){ this.stops++; this.ended?.() }
    destroy(){ this.destroys++; this.fail?.() }
  }
  const sound=createSoundPlayer()
  t.after(()=>{
    sound.close()
    if (original) Object.defineProperty(globalThis,'AudioPlayer',original)
    else delete globalThis.AudioPlayer
  })
  return {sound,players}
}

test('one loop and one effect play locally, duck for the reader and never restart on repaint',t=>{
  const {sound,players}=device(t)
  sound.track('11A')
  sound.effect('door')
  const [music,door]=players
  assert.equal(music.path,'/assets/sound/11A.ogg')
  assert.equal(door.path,'/assets/sound/door.ogg')
  assert.equal(music.autoplay,false)
  assert.equal(music.loop,true)
  assert.equal(door.loop,false)
  assert.deepEqual(music.plays,[])
  sound.speaking(true)
  music.volume=door.volume=1
  music.ready(); door.ready(); music.ready()
  sound.track('11A')
  assert.equal(players.length,2)
  assert.deepEqual(music.plays,[.06])
  assert.deepEqual(door.plays,[.16])
  sound.speaking(false)
  assert.equal(music.volume,.24)
  assert.equal(door.volume,.42)
  sound.effect('climb')
  const climb=players[2]
  door.ended(); door.ready(); door.fail()
  assert.equal(door.destroys,1)
  assert.equal(climb.stops,0)
  climb.ready(); climb.ended()
  assert.equal(climb.destroys,1)
  assert.equal(music.stops,0)
  sound.track('')
  assert.equal(music.destroys,1)
})

test('capture pauses in place, drops effects and defers a new location until resume',t=>{
  const {sound,players}=device(t)
  sound.track('01A'); sound.effect('gear')
  const [music,gear]=players
  music.ready(); gear.ready()
  music.currentTime=14
  sound.pause(true); sound.pause(true)
  gear.ready(); music.ready()
  sound.effect('door')
  assert.equal(music.pauses,1)
  assert.equal(gear.destroys,1)
  assert.equal(players.length,2)
  assert.equal(music.plays.length,1)
  sound.pause(false); sound.pause(false)
  assert.equal(music.plays.length,2)
  assert.equal(music.currentTime,14)
  assert.equal(music.stops,0)
  sound.pause(true)
  sound.track('02B'); sound.track('03A')
  assert.equal(music.destroys,1)
  assert.equal(players.length,2)
  sound.pause(false)
  const next=players[2]
  assert.equal(next.path,'/assets/sound/03A.ogg')
  sound.pause(true); next.ready()
  assert.equal(next.plays.length,0)
  sound.pause(false)
  assert.equal(next.plays.length,1)
})

test('ending music plays once even across pauses and repeated selections',t=>{
  const {sound,players}=device(t)
  sound.pause(true)
  sound.track('End07A',false)
  sound.pause(false)
  const ending=players[0]
  assert.equal(ending.loop,false)
  ending.ready(); ending.ended()
  sound.track('End07A',false)
  sound.pause(true); sound.pause(false)
  ending.ready(); ending.ended()
  assert.equal(players.length,1)
  assert.equal(ending.plays.length,1)
  assert.equal(ending.destroys,1)
  sound.track('01A')
  sound.track('End07A',false)
  players[2].ready()
  assert.equal(players[2].plays.length,1)
  sound.close()
  sound.track('End07A',false)
  assert.equal(players.length,4)
})

test('late ready, error and end events after changing scenes or closing cannot revive old players',t=>{
  const {sound,players}=device(t)
  sound.track('03A')
  sound.track('04B')
  sound.effect('latch')
  const [old,music,latch]=players
  old.ready(); old.fail()
  assert.equal(music.stops,0)
  sound.speaking(true)
  sound.pause(true)
  sound.close(); sound.close()
  sound.track('04B')
  music.ready(); latch.ready(); latch.ended(); music.fail()
  for (const player of [old,music,latch]) {
    assert.equal(player.plays.length,0)
    assert.equal(player.stops,1)
    assert.equal(player.destroys,1)
  }
  players[3].ready()
  assert.deepEqual(players[3].plays,[.24])
})

test('a late play cannot leak into capture or abort the resumed track',async t=>{
  const {sound,players}=device(t)
  sound.track('01A')
  const music=players[0]
  const first=Promise.withResolvers()
  music.result=first.promise
  music.ready()
  sound.pause(true)
  first.resolve()
  await first.promise
  assert.equal(music.pauses,2)
  const second=Promise.withResolvers()
  music.result=second.promise
  sound.pause(false); sound.pause(true)
  music.result=undefined
  sound.pause(false)
  second.reject(Error('interrupted'))
  await Promise.resolve()
  assert.equal(music.destroys,0)
  assert.equal(music.plays.length,3)
})

test('missing or failed native output is silent, bounded, and does not break later scenes',async t=>{
  const {sound,players}=device(t)
  sound.track('01A')
  players[0].result=Promise.reject(Error('decoder unavailable'))
  players[0].ready()
  await Promise.resolve()
  sound.track('01A'); sound.pause(true); sound.pause(false)
  assert.equal(players.length,1)
  assert.equal(players[0].destroys,1)
  sound.track('02A')
  players[1].ready()
  assert.equal(players[1].plays.length,1)
  sound.effect('gear')
  players[2].play=()=>{throw Error('failed')}
  players[2].ready()
  assert.equal(players[2].destroys,1)
  assert.equal(players[1].stops,0)
  globalThis.AudioPlayer=class {constructor(){throw Error('unsupported')}}
  sound.track('03A'); sound.effect('gear')
  delete globalThis.AudioPlayer
  sound.track('04B'); sound.effect('door')
  sound.speaking(true); sound.pause(true); sound.close()
})
