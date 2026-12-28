// Exercise the packaged, optimized page with a small native host. The CLI's
// structure checks alone do not detect missing static module imports.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readdirSync, readFileSync, writeFileSync, statSync, rmSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { tracks } from '../app/score.js'
import { effects } from '../app/foley.js'
const file = 'dist/storm-coast.aix'
const size = statSync(file).size
assert.ok(size && size <= 2097152, 'AIX must fit the 2 MiB limit')
const dir = mkdtempSync('.check-')
try {
  execFileSync('unzip',['-oq',file,'-d',dir])
  const sound=dir+'/assets/sound/'
  const expected=[...tracks,...effects].map(name=>name+'.ogg').sort()
  assert.deepEqual(readdirSync(sound).sort(),expected)
  for (const name of expected) {
    const data=readFileSync(sound+name)
    assert.ok(data.equals(readFileSync('app/assets/sound/'+name)),name)
    assert.equal(data.toString('ascii',0,4),'OggS',name)
    assert.equal(data.toString('ascii',28,36),'OpusHead',name)
    assert.equal(data[37],1,'mono '+name)
  }
  assert.match(readFileSync(dir+'/MusicCredits.txt','utf8'),/Shadanakar Music[\s\S]*CC BY 4\.0/)
  console.log('Packaged sound verified · '+tracks.length+' tracks · '+effects.length+' effects')
  const source = dir + '/pages/index/index'
  const code = readFileSync(source+'.ink','utf8').match(/<script setup>([\s\S]*?)<\/script>/)[1]
  writeFileSync(source+'.js', code)
  const screen = []
  let frames = 0
  globalThis.wx = {createCanvasContext: () => ({
    fillRect(x,y,w,h) { assert.ok(x>=0 && y>=0 && x+w<=480 && y+h<=320 && w>0 && h>0) },
    fillText(t,x,y) { assert.ok(x>=0 && x<480 && y>=0 && y<320); screen.push(t) },
    flush() { frames++ }
  })}
  const sounds=[]
  globalThis.AudioPlayer=class {
    onCanplay(f){this.ready=f}
    onError(){} onEnded(){}
    set src(path){this.path=path; sounds.push(this); this.ready()}
    play(){this.playing=true}
    pause(){this.playing=false}
    stop(){this.playing=false}
    destroy(){this.closed=true}
  }
  const store = new Map()
  globalThis.localStorage = {getItem:k=>store.get(k), setItem:(k,v)=>store.set(k,v)}
  const page = (await import(pathToFileURL(source+'.js'))).default
  const start = () => { page.onLoad(); page.onShow(); page.onReady() }
  const key = code => { page.onKeyDown({code}); page.onKeyUp({code}) }
  start()
  assert.ok(screen.includes('风暴海崖') && frames>0)
  key('ArrowDown'); key('Enter')
  assert.ok(screen.includes('海崖木牌'))
  assert.deepEqual(sounds.map(p=>p.path),['/assets/sound/11A.ogg','/assets/sound/interact.ogg'])
  assert.ok(sounds.every(p=>p.playing))
  key('Backspace')
  assert.ok(screen.includes('语音输入'))
  page.onHide(); page.onUnload()
  assert.ok(sounds.every(p=>p.closed && !p.playing))
  screen.length = 0
  start()
  assert.ok(screen.includes('海崖木牌'), 'progress should survive a cold launch')
  page.onHide(); page.onUnload()
  console.log('Packaged page verified · '+size+' / 2097152 bytes')
} finally { rmSync(dir,{recursive:true,force:true}) }
