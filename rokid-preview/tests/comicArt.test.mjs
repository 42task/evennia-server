import assert from 'node:assert/strict'
import test from 'node:test'
import {readFile} from 'node:fs/promises'
import {sceneMarkup} from '../src/comicArt.js'

test('all illustrated routes have a complete self-contained scene and deterministic artwork',async()=>{
  const art='coast dash fall chain tree inn strap cross east eastBelt wind gate hall cell tomb spirit battle freed victor escape lost'.split(' ')
  for (const id of art) {
    const svg=await sceneMarkup(id)
    assert.match(svg,/^<svg[^>]+width="1024" height="512"/,id)
    assert.doesNotMatch(svg,/undefined|NaN|<script|<foreignObject|href="(?!#)/i,id)
    assert.ok(svg===await sceneMarkup(id),id)
    for (const [,ref] of svg.matchAll(/(?:href="|url\()#([\w-]+)/g)) {
      assert.ok(svg.includes('id="'+ref+'"'),id+' must define '+ref)
    }
  }
  assert.notEqual(await sceneMarkup('east'),await sceneMarkup('eastBelt'))
})
test('three inn closeups use the local illustrated sheet, interludes need no image',async()=>{
  for (const id of ['keeper','tea','sword','interlude']) assert.equal(await sceneMarkup(id),'')
  const sheet=await readFile(new URL('../public/comic/innkeeper.webp',import.meta.url))
  assert.equal(sheet.toString('ascii',8,12),'WEBP')
})
