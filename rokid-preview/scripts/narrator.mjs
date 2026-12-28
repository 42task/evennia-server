// Local preview only. Synthesize game-authored text, never browser-supplied text.
import {execFile} from 'node:child_process'
import {promisify} from 'node:util'
import {mkdtemp,readFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {initial,view} from '../src/game.js'

const run = promisify(execFile)
export function linesFor(url) {
  const [scene,seal,sword,clue,inn] = url.split('/').pop().split('.')
  if (!/^[a-z]+$/.test(scene) || !/^[0-4]$/.test(seal) ||
      ![sword,clue,inn].every(x=>x==='0'||x==='1')) return null
  try {
    const screen = view({...initial([],0),scene,seal:Number(seal),sword:sword==='1',clue:clue==='1',told:inn==='1'})
    return screen.place+'。'+screen.lines.join('')
  } catch {return null}
}

export async function renderLocal(text) {
  const dir = await mkdtemp(join(tmpdir(),'storm-narrator-'))
  const path = join(dir,'line.wav')
  try {
    await run('/usr/bin/say',['-v','Tingting','-r','205','-o',path,'--data-format=LEI16@22050',text],{timeout:9000})
    const audio=await readFile(path)
    if (audio.length<=4096) throw Error('No local audio')
    return audio
  } finally {
    await rm(dir,{recursive:true,force:true})
  }
}

export function narratorPlugin() {
  return {
    name:'local-narrator',
    configureServer(server) {
      const cache=new Map()
      server.middlewares.use('/__local/narrate',async(req,res)=>{
        const allowed = ['127.0.0.1','::1','::ffff:127.0.0.1'].includes(req.socket.remoteAddress)
        const text = linesFor(req.url)
        if (process.platform!=='darwin' || req.method!=='GET' || !allowed ||
            req.headers['sec-fetch-site']==='cross-site' || !text) {
          res.writeHead(404).end()
          return
        }
        try {
          if (!cache.has(text)) cache.set(text,renderLocal(text))
          const data = await cache.get(text)
          res.writeHead(200,{'Content-Type':'audio/wav','Content-Length':data.length,'Cache-Control':'private, max-age=300'})
          res.end(data)
        } catch {
          cache.delete(text)
          res.writeHead(503).end()
        }
      })
    },
  }
}
