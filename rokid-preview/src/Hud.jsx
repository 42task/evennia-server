import {useRef} from 'react'
import {
  HeartStraightIcon, CaretRightIcon, UserIcon, SwordIcon, MapPinIcon, MicrophoneIcon,
  WechatLogoIcon, WaveformIcon, CheckCircleIcon, ArrowRightIcon, BookOpenTextIcon
} from '@phosphor-icons/react'
import {endings,weapon} from './game'
import {chapterNo} from './novel'

export function Hud({s,profile,screen,choose,move,speech,feedback,onAccount,chapter,onRead}) {
  const down=useRef(null)
  const suppress=useRef(false)
  const start=Math.min(Math.max(0,s.pick-1),Math.max(0,screen.actions.length-3))
  const more=screen.actions.length>3
  const end=endings[s.scene]||s.scene==='lost'
  const busy=speech.phase!=='idle'
  return <section className="hud" aria-label="Rokid 眼镜视野"
    onPointerDown={e=>{down.current=e.clientY;suppress.current=false}}
    onPointerCancel={()=>{down.current=null}}
    onPointerUp={e=>{
      if (down.current===null || busy || !profile.bound) return
      const delta=e.clientY-down.current
      down.current=null
      if (Math.abs(delta)>28) {suppress.current=true;move(delta>0?'next':'prev')}
    }}
    onClickCapture={e=>{if(suppress.current && e.detail){suppress.current=false;e.stopPropagation()}}}
    onClick={e=>{if (profile.bound && !busy && !e.target.closest('button')) choose(s.pick)}}>
    <div className="glass">
      {profile.bound ? <>
        <div className="stats">
          <span className="nickname"><UserIcon weight="bold"/><b>{profile.name}</b></span>
          <span className="life" aria-label={'体力 '+s.hp+' / 3'}>{[0,1,2].map(i=><HeartStraightIcon key={i} weight={i<s.hp?'fill':'regular'}/>)}</span>
          <span className="weapon"><SwordIcon weight="bold"/>{weapon(s)}</span>
        </div>
        <div className="narration" key={s.steps} aria-live="polite">
          <h2>{end ? <CheckCircleIcon weight="bold"/>:<MapPinIcon weight="bold"/>}{screen.place}
            {end && <small>{s.steps} 步 · {s.endings.length}/3 结局</small>}
            {more && <small>{s.pick+1} / {screen.actions.length}</small>}</h2>
          {screen.lines.map(line=><p key={line}>{line}</p>)}
        </div>
        <div className="choices">
          {screen.actions.slice(start,start+3).map((act,i)=>{
            const index=i+start
            return <button key={act.command} className={'choice'+(s.pick===index?' selected':'')}
              aria-label={act.title} aria-current={s.pick===index} onClick={()=>choose(index)} disabled={busy}>
              <CaretRightIcon weight="fill" aria-hidden="true"/>{act.title}
              {index===s.pick && <span className="confirm-tip">轻点确认</span>}
            </button>
          })}
        </div>
        <div className={'voice-line '+speech.phase} aria-live="polite">
          {busy?<><WaveformIcon weight="bold"/><span>{speech.words || (speech.phase==='wait'?'正在识别…':speech.phase==='connect'?'正在连接…':'正在聆听，松开发送')}</span></>:
            chapter ? <><CheckCircleIcon/><span>小说已添新章</span><button className="chapter-link" onClick={onRead}><BookOpenTextIcon/>阅读{chapterNo(chapter-1)}<ArrowRightIcon/></button></>:
            feedback?<><CheckCircleIcon weight="bold"/><span>{feedback.raw}</span>{feedback.raw&&<ArrowRightIcon/>}<b>{feedback.command}</b></>:
            <><MicrophoneIcon weight="bold"/>按住镜腿说话<span className="hud-help">上下滑动选择</span></>}
        </div>
      </> : <div className="unbound">
        <WechatLogoIcon weight="fill"/><h2>绑定微信小程序</h2>
        <p>绑定后，眼镜会自动载入你的角色。</p>
        <button onClick={onAccount}>打开小程序绑定</button>
      </div>}
    </div>
  </section>
}
