// Exercise the packaged, optimized page with a small native host. The CLI's
// structure checks alone do not detect missing static module imports.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, writeFileSync, statSync, rmSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
const file = 'dist/storm-coast.aix'
const size = statSync(file).size
assert.ok(size && size <= 2097152, 'AIX must fit the 2 MiB limit')
const dir = mkdtempSync('.check-')
try {
  execFileSync('unzip',['-oq',file,'-d',dir])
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
  const store = new Map()
  globalThis.localStorage = {getItem:k=>store.get(k), setItem:(k,v)=>store.set(k,v)}
  const page = (await import(pathToFileURL(source+'.js'))).default
  const start = () => { page.onLoad(); page.onShow(); page.onReady() }
  const key = code => { page.onKeyDown({code}); page.onKeyUp({code}) }
  start()
  assert.ok(screen.includes('风暴海崖') && frames>0)
  key('ArrowDown'); key('Enter')
  assert.ok(screen.includes('海崖木牌'))
  key('Backspace')
  assert.ok(screen.includes('语音输入'))
  page.onHide(); page.onUnload()
  screen.length = 0
  start()
  assert.ok(screen.includes('海崖木牌'), 'progress should survive a cold launch')
  page.onHide(); page.onUnload()
  console.log('Packaged page verified · '+size+' / 2097152 bytes')
} finally { rmSync(dir,{recursive:true,force:true}) }
