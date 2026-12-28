import {chapterKind,eventFor,facts} from './novelEvents.js'
import {novelDraft} from './novelDraft.js'

const archiveLimit=5

// Keep books separate from the shared glasses reducer. A new run can never
// inherit the last run's clues, even if both journeys end at the same place.
export function newBook(previous) {
  const archive=previous?.archive || []
  return {chapters:[], pending:[], archive:previous?.chapters.length
    ? [previous.chapters,...archive].slice(0,archiveLimit) : archive}
}

function append(events, id) {
  if (!id || id===events.at(-1)) return events
  if (events.length<64) return [...events,id]
  // Bound long detours without dropping one-off choices such as the innkeeper's
  // advice. Keep the first occurrence of every fact and the latest actions.
  const prefix=[...new Set(events.slice(0,40))]
  return [...prefix,...events.slice(-24),id].slice(-64)
}

export function addStep(book, row, seal, step) {
  let events=append(book.pending,eventFor(row,seal))
  if (row.to==='潮水漫过') events=append(events,'lost')
  const kind=chapterKind(events.at(-1))
  if (!kind || book.chapters.some(c=>c.kind===kind)) return {...book,pending:events}
  const earlier=book.chapters.flatMap(c=>c.events)
  const draft=novelDraft(kind,events,earlier)
  const page={kind,events,step,source:'local',...draft}
  return {...book,pending:[],chapters:[...book.chapters,page]}
}

function validEvents(events) {
  return Array.isArray(events) && events.length<=64 &&
    events.every(id=>typeof id==='string' && Object.hasOwn(facts,id))
}
function validPages(pages) {
  return Array.isArray(pages) && pages.length<=3 && pages.every((p,i)=>
    p && Number.isSafeInteger(p.step) && p.step>(pages[i-1]?.step || 0) &&
    validEvents(p.events) && p.kind && chapterKind(p.events.at(-1))===p.kind &&
    ['local','ai','edited'].includes(p.source) &&
    typeof p.title==='string' && p.title.trim() && p.title.length<=40 &&
    typeof p.text==='string' && p.text.trim() && p.text.length<=3000)
}

export function restoreBook(game, book) {
  const archive=Array.isArray(book?.archive)
    ? book.archive.filter(pages=>validPages(pages) && pages.length).slice(0,archiveLimit) : []
  const current=validPages(book?.chapters) && (book.chapters.at(-1)?.step || 0)<=game.steps
  if (current && validEvents(book.pending)) return {chapters:book.chapters,pending:book.pending,archive}
  // Old saves have only the last twenty accepted commands. Rebuild exclusively
  // from that window, without guessing earlier events or starting a paid call.
  const start=game.steps-game.log.length
  const chapters=current?book.chapters:[]
  const lastStep=chapters.at(-1)?.step || 0
  return game.log.reduce((b,row,i)=>start+i+1<=lastStep?b:addStep(b,row,game.seal,start+i+1),
    {chapters,pending:[],archive})
}

// Keep user text out of the model request, including changes to earlier pages.
export function writingRequest(chapters, chapter) {
  const index=chapters.indexOf(chapter)
  if (index<0 || chapter.source!=='local') return null
  return {kind:chapter.kind,events:chapter.events,earlier:chapters.slice(0,index).flatMap(c=>c.events)}
}

export function revise(book, chapter, title, text, source) {
  // Immutable references protect manual edits and new runs from late replies.
  const update=pages=>pages.map(p=>p===chapter?{...p,title,text,source}:p)
  return {...book,chapters:update(book.chapters),archive:book.archive.map(update)}
}

export const chapterNo=i=>'第'+'一二三'[i]+'章'
export function manuscript(chapters, name) {
  return ['《风暴海岸》',name+'的冒险',...chapters.map((c,i)=>chapterNo(i)+'　'+c.title+'\n\n'+c.text)].join('\n\n')
}
