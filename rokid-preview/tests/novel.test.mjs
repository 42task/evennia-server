import test from 'node:test'
import assert from 'node:assert/strict'
import {initial,input,view} from '../src/game.js'
import {addStep,manuscript,newBook,restoreBook,revise,writingRequest} from '../src/novel.js'
import {facts,eventFor} from '../src/novelEvents.js'

function run(route,seal=0,game=initial([],(seal+.5)/5),book=newBook()) {
  for (const to of route) {
    const pick=view(game).actions.findIndex(a=>a.to===to)
    assert.notEqual(pick,-1,game.scene+' -> '+to)
    game=input({...game,pick},'ok')
    book=addStep(book,game.log.at(-1),game.seal,game.steps)
  }
  return {book,game}
}

const inn=['tree','outside','inn','talk','tea','blade','outside','cliff']
const bridge=['bridge','wind','crossed']
const path=['gate','carving','hall','tomb']
const ending=['spirit','battle','parry','victor']

test('every accepted command maps to known events, including all five tombs and lethal hits',()=>{
  for (let seal=0;seal<5;seal++) {
    const queue=[initial([],(seal+.5)/5)], seen=new Set()
    for (const s of queue) {
      const {steps,log,endings,...flags}=s
      const key=JSON.stringify(flags)
      if (seen.has(key)) continue
      seen.add(key)
      view(s).actions.forEach((action,pick)=>{
        if (action.to==='new') return
        const next=input({...s,pick},'ok')
        const row=next.log.at(-1)
        const id=eventFor(row,s.seal)
        assert.ok(Object.hasOwn(facts,id),JSON.stringify(row))
        if (action.to==='tomb') assert.equal(id,'tomb'+seal)
        if (next.scene==='lost') assert.match(id,/^(wrong[0-4]|jumpFall|rushFall|wound)$/)
        queue.push(next)
      })
    }
  }
})

test('separates chapters on first arrival, keeps meaningful detours past twenty steps',()=>{
  const loops=Array(80).fill(['bridge','wind','cliff']).flat()
  const {game,book}=run(['bridge','ledge','cliff',...inn,...loops,'bridge','crossed',
    'gate','carving','hall','cell','hall','tomb','hall','tomb','spirit','freed'],3)
  assert.equal(game.log.length,20)
  assert.deepEqual(book.chapters.map(p=>p.kind),['bridge','tomb','ending'])
  const [first,second,last]=book.chapters
  assert.ok(first.events.length<=64)
  for (const id of ['rushFall','chain','talk','tea','blade','strap']) assert.ok(first.events.includes(id))
  assert.deepEqual(second.events,['gate','carving3','hall','wrong0','passage','tomb3'])
  assert.deepEqual(last.events,['returnHall','tomb3','spirit','freed'])
  assert.deepEqual(restoreBook(game,JSON.parse(JSON.stringify(book))),book)
  assert.deepEqual(book.pending,[])
})

test('a fatal fall, a trap or a lost duel closes the run without granting an ending',()=>{
  const falls=['bridge','ledge','cliff','bridge','ledge','cliff']
  for (const [route,event] of [
    [['bridge','wind','ledge'],'jumpFall'],
    [[...bridge,'gate','hall','cell'],'wrong0'],
    [[...bridge,...path,'spirit','battle','wound'],'wound']
  ]) {
    const {book,game}=run([...falls,...route])
    assert.equal(game.scene,'lost')
    assert.deepEqual(game.endings,[])
    assert.equal(book.chapters.at(-1).kind,'lost')
    assert.deepEqual(book.chapters.at(-1).events.slice(-2),[event,'lost'])
  }
})

test('legacy saves recover known steps, never invent a missing earlier chapter',()=>{
  const {game,book}=run([...bridge,...path,...ending])
  assert.deepEqual(restoreBook(game,undefined),book)
  const partial=restoreBook({...game,log:game.log.slice(-4)})
  assert.deepEqual(partial.chapters.map(p=>p.kind),['ending'])
  assert.deepEqual(partial.chapters[0].events,['spirit','battle','parry','victor'])
})

test('private edits never enter model payloads or get overwritten by a late response',()=>{
  const {book}=run([...bridge,...path,'spirit','escape'])
  const [first,second,last]=book.chapters
  const changed=revise(book,first,'港口','我手写的一段记忆','edited')
  assert.equal(writingRequest(changed.chapters,changed.chapters[0]),null)
  assert.deepEqual(writingRequest(changed.chapters,second),{
    kind:'tomb',events:second.events,earlier:first.events
  })
  assert.deepEqual(revise(changed,first,'迟到的标题','迟到的正文','ai'),changed)
  const text=manuscript(changed.chapters,'听潮人')
  assert.ok(text.includes('第一章　港口\n\n我手写的一段记忆'))
  assert.ok(text.includes('第三章　'+last.title))
  assert.ok(!text.includes('undefined'))
})

test('old jobs update only their archived journey and restarts cap the library at five volumes',()=>{
  const route=[...bridge,...path,...ending]
  const {book}=run(route)
  const {book:again}=run(route,0,undefined,newBook(book))
  const revised=revise(again,book.chapters[0],'海上的风','我走过吊桥。','ai')
  assert.equal(revised.archive[0][0].title,'海上的风')
  assert.equal(revised.chapters[0].source,'local')
  assert.equal(writingRequest(revised.chapters,book.chapters[0]),null)
  let current=revised
  for (let i=0;i<7;i++) current=run(route,0,undefined,newBook(current)).book
  assert.equal(current.archive.length,5)
  assert.equal(newBook(newBook(current)).archive.length,5)
})

test('one corrupt archive or event buffer never discards the edited current chapter',()=>{
  const {game,book}=run([...bridge,'gate'])
  const edited=revise(book,book.chapters[0],'我自己的故事','改过的稿子。','edited')
  const damaged={...edited,pending:['unknown'],archive:[null,book.chapters,[{}]]}
  const restored=restoreBook(game,damaged)
  assert.deepEqual(restored.chapters,edited.chapters)
  assert.deepEqual(restored.pending,['gate'])
  assert.deepEqual(restored.archive,[book.chapters])
})
