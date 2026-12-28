// Generates a one-off AIUI debug page outside the installed app. It drives
// the genuine game through page-level keys without touching a real save,
// account, microphone, speaker, or camera. Never package this page.
import {readFileSync, writeFileSync, mkdirSync} from 'node:fs'
import {buildSync} from '../../rokid-preview/node_modules/esbuild/lib/main.js'
const out='../.local/storm-glasses'
mkdirSync(out,{recursive:true})
const page=readFileSync('app/pages/index/index.ink','utf8')
const js = `
import {createGame} from './app/gamepad.js'
import {createKeys} from './app/keys.js'
import {draw} from './app/display.js'
import {tombs} from './app/shared/game.js'

const say = t => console.log('[coast-check] '+t)
const storage = {
  getItem: k=>localStorage.getItem('storm.qa.'+k),
  setItem: (k,v)=>localStorage.setItem('storm.qa.'+k,v)
}
const reset = () => localStorage.removeItem('storm.qa.coast.game.1.guest')
const saved = () => JSON.parse(storage.getItem('coast.game.1.guest'))
export default {
  onReady(){
    try {
      say('recognition='+typeof SpeechRecognition+' tts='+typeof globalThis.speechSynthesis?.synthesize+' player='+typeof SpeechAudioPlayer+' digest='+typeof globalThis.crypto?.subtle?.digest+' storage='+typeof localStorage+' hasOwn='+typeof Object.hasOwn+' encoder='+typeof TextEncoder+' camera='+typeof BarcodeDetector)
      reset()
      const c=wx.createCanvasContext('screen')
      let frame
      const boot = () => {
        this.game?.dispose()
        this.game=createGame({storage, binding:({onState})=>({
          restore(){onState({phase:'unbound'})}, dispose(){}
        }),paint:m=>{frame=m;draw(c,m);c.flush()}})
        this.keys=createKeys(this.game)
        this.game.show()
      }
      boot()
      const key = code=>{this.onKeyDown({code});this.onKeyUp({code})}
      const next = label=>{
        const i=frame.options.indexOf(label)
        if (i<0) throw Error('option '+label)
        for(let j=0;frame.pick!==i && j<9;j++) key('ArrowDown')
        key('Enter')
      }
      const stages=[
        [500,()=>{next('爬上老树');next('沿北边小路走');next('走进客栈')}],
        [3300,()=>{next('向掌柜打听古堡');next('从桶里取剑');boot()
          if(frame.steps!==5 || !saved().sword || !saved().told) throw Error('storage')
          say('PASS reloaded 5 steps')
          key('Backspace');next('冒险手记')}],
        [3000,()=>{key('Enter');next('离开客栈');next('向南返回海崖');next('踏上吊桥')
          next('用剑带扣住桥索');next('穿过残破门楼');next('查看方尖碑')}],
        [2600,()=>{next('走下石阶');next(tombs[saved().seal][0]);next('取出雷鸣阔剑')}],
        [2800,()=>{next('念出碑上的誓言')
          if(saved().endings[0]!=='freed')throw Error('ending')
          say('PASS freed '+frame.steps);reset()}]
      ]
      const step=()=>{
        if (!stages.length)return
        const [delay,action]=stages.shift()
        this.job=setTimeout(()=>{
          try{action();say('stage '+frame.title+' '+frame.panel);step()}
          catch(e){say('FAIL '+String(e).slice(0,100))}
        },delay)
      }
      step()
    } catch(e) {say('FAIL boot '+String(e).slice(0,100))}
  },
  onKeyDown(e){this.keys.key(e,false)},
  onKeyUp(e){this.keys.key(e,true)},
  onUnload(){if(this.job!=null)clearTimeout(this.job);this.game?.dispose()}
}
`
const code=buildSync({stdin:{contents:js, resolveDir:process.cwd()},write:false,format:'esm',bundle:true,minify:true,charset:'utf8',target:'es2020',external:['open']}).outputFiles[0].text
writeFileSync(out+'/smoke.ink',page.replace(/<script setup>[\s\S]*?<\/script>/,()=>'<script setup>\n'+code+'\n</script>'))
