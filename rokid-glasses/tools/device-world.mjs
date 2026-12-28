// Run only with the disposable identity service via adb reverse. Production
// cannot select a server or use a fixture token. No credentials are inputs.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {buildSync} from '../../rokid-preview/node_modules/esbuild/lib/main.js'
const port=Number(process.argv[2])
if(!Number.isInteger(port)||port<1024||port>65535)throw Error('Expected a USB reverse port')
const out='../.local/storm-glasses'
mkdirSync(out,{recursive:true})
const page=readFileSync('app/pages/index/index.ink','utf8')
const src=`
import {createGame} from './app/gamepad.js'
import {createKeys} from './app/keys.js'
import {draw} from './app/display.js'
import {createPortal} from './app/portal.js'

const report=text=>console.log('[coast-world] '+text)
const portal=handlers=>createPortal({...handlers,request:async(url,o)=>{
  const route=url.split('/').pop()
  try {
    const response=await fetch('http://127.0.0.1:${port}/mud/mini/'+route,o)
    if (route!=='poll'||!response.ok)report(route+' HTTP '+response.status)
    return response
  } catch(e){report(route+' '+e.name);throw e}
}})
const binding=({onState})=>({
  restore(){onState({phase:'bound',user:{name:'测试旅人',id:'qa16'}})},
  enter(world){world.connect((16).toString(16).padStart(64,'0'));return true},
  dispose(){}
})
export default {
  onReady(){
    report('WHIP='+typeof WHIPSession+' WebAudio='+typeof AudioContext); const c=wx.createCanvasContext('screen')
    let frame, sequence=false
    const key=code=>{this.onKeyDown({code});this.onKeyUp({code})}
    const choose=label=>{
      const state=frame.online||frame
      const i=state.options.indexOf(label)
      if(i<0)throw Error('missing option '+label)
      for(let n=0;n<20&&(frame.online||frame).pick!==i;n++)key('ArrowDown')
      key('Enter')
    }
    const stages=[
      [4000,()=>{key('Backspace');choose('同房旅人')}],
      [4000,()=>{key('Enter');key('Backspace');choose('房间发言');choose('大家好！');choose('确认发言')}],
      [4700,()=>{choose('爬树')}],
      [4000,()=>{choose('北边小路')}],
      [4000,()=>{choose('返回海崖')}],
      [3500,()=>{report('finished');this.game.hide()}]
    ]
    const next=()=>{
      if(!stages.length)return
      const [ms,action]=stages.shift()
      this.job=setTimeout(()=>{try{action();next()}catch(e){report('FAIL '+e.name)}},ms)
    }
    try{
      this.game=createGame({portal,binding,storage:{getItem:()=>null,setItem(){}},paint:m=>{
        frame=m;draw(c,m);c.flush()
        const w=m.online
        if(w?.mode==='error')report('error '+w.failure)
        if(w?.mode==='room'){
          report('room '+w.title+' '+w.room.players?.length+' others')
          if(!sequence){sequence=true;next()}
        }
      }})
      this.keys=createKeys(this.game)
      this.game.show()
      key('Backspace');choose('多人世界');choose('进入多人世界')
    }catch(e){report('FAIL boot '+e.name)}
  },
  onKeyDown(e){this.keys.key(e,false)},
  onKeyUp(e){this.keys.key(e,true)},
  onUnload(){if(this.job!=null)clearTimeout(this.job);this.game?.dispose()}
}
`
const code=buildSync({stdin:{contents:src,resolveDir:process.cwd()},write:false,format:'esm',bundle:true,minify:true,charset:'utf8',target:'es2020',external:['open']}).outputFiles[0].text
writeFileSync(out+'/world.ink',page.replace(/<script setup>[\s\S]*?<\/script>/,()=>'<script setup>\n'+code+'\n</script>'))
