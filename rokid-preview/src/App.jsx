import {useEffect, useMemo, useRef, useState} from 'react'
import {
  ArrowDownIcon, ArrowUpIcon, ArrowsInIcon, ArrowsOutIcon, BookOpenTextIcon, CaretDownIcon,
  EyeglassesIcon, ImageIcon, KeyboardIcon, KeyReturnIcon, LighthouseIcon, MicrophoneIcon,
  QuestionIcon, SpeakerHighIcon, SpeakerSlashIcon, WaveformIcon, WechatLogoIcon, ChatCircleDotsIcon
} from '@phosphor-icons/react'
import {initial,input,valid,view} from './game'
import {resolve} from './intent'
import {useSpeech} from './useSpeech'
import {Account} from './Account'
import {Hud} from './Hud'
import {Guide,Journal,Modal,TextEntry} from './Dialogs'
import {narrator} from './narration'
import {Novel} from './NovelReader'
import {addStep,newBook,restoreBook,revise} from './novel'
import {useNovelist} from './useNovelist'

const key='storm-coast:rokid:v2'
const titles={account:'微信小程序',help:'语音冒险指南',journal:'冒险手记',novel:'我的小说',type:'文字模拟语音'}
function load() {
  try {
    const save=JSON.parse(localStorage.getItem(key))
    if (save && valid(save.game) && typeof save.profile?.bound==='boolean' &&
      typeof save.profile.name==='string' && save.profile.name.length<=24)
      return {...save,book:restoreBook(save.game,save.book)}
  } catch { /* an unavailable store should not prevent local play */ }
  return {game:initial(),profile:{bound:true,name:'听潮人'},book:newBook()}
}

export function App() {
  const [record,setRecord]=useState(load)
  const {game:s,profile,book}=record
  const writer=useNovelist((page,title,text)=>updatePage(page,title,text,'ai'))
  const screen=view(s)
  const [dialog,setDialog]=useState('')
  const [draft,setDraft]=useState({})
  const [mono,setMono]=useState(false)
  const [full,setFull]=useState(false)
  const [sound,setSound]=useState(false)
  const [notice,setNotice]=useState('')
  const [storageWarning,setStorageWarning]=useState('')
  const lastSave=useRef()
  const unsaved=useRef(false)
  const [feedback,setFeedback]=useState(null)
  const audio=useRef(null)
  const wheel=useRef(0)
  const press=useRef(null)
  const [reading,setReading]=useState(false)
  const reader=useMemo(()=>narrator({
    synth:window.speechSynthesis,Utterance:window.SpeechSynthesisUtterance,
    createAudio:src=>new Audio(src),mac:__MAC_NARRATION__,
    onUnavailable:()=>{setReading(false);setNotice('未找到可用的本机中文语音，已保留文字反馈')}
  }),[])
  const voice=useSpeech(submit, type, screen.actions.map(a=>a.command))
  const speaking=voice.speech.phase!=='idle'

  function updatePage(page,title,text,source='edited') {
    setRecord(r=>({...r,book:revise(r.book,page,title,text,source)}))
  }
  function saveGame(game) {setRecord(r=>({...r,game}))}
  function restart(game) {
    writer.stop()
    setRecord(r=>({...r,game,book:newBook(r.book)}))
    setFeedback(null)
    close()
  }
  function updateProfile(patch) {setRecord(r=>({...r,profile:{...r.profile,...patch}}))}
  function allowExit() {
    return !unsaved.current || window.confirm('正文或标题还没有保存。放弃这次修改吗？')
  }
  function open(next) {
    if (!allowExit()) return
    voice.cancel()
    reader.stop()
    setDialog(next)
  }
  function close() {if (allowExit()) setDialog('')}
  function type(message='',prefill='') {
    setDraft({message,prefill})
    open('type')
  }
  function move(dir) {
    if (!profile.bound || voice.busy() || dialog) return
    setFeedback(null)
    saveGame(input(s,dir))
  }
  function choose(i,raw='') {
    if (!profile.bound || voice.busy() || !screen.actions[i]) return
    const a=screen.actions[i]
    setFeedback({raw:raw.trim(), command:a.command})
    const next=input({...s,pick:i},'ok')
    if (!next.steps) restart(next)
    else {
      const updated=addStep(book,next.log.at(-1),next.seal,next.steps)
      const added=updated.chapters.length>book.chapters.length ? updated.chapters.at(-1) : null
      // A model reply may have revised a previous chapter in the same render.
      setRecord(r=>({...r,game:next,book:{
        ...r.book,pending:updated.pending,chapters:added?[...r.book.chapters,added]:r.book.chapters
      }}))
      if (added && writer.auto) writer.write(updated.chapters,added)
    }
    if (reading) reader.read(next,view(next))
    close()
  }
  function submit(raw,standard) {
    if (standard!==undefined) {
      const i=screen.actions.findIndex(a=>a.command===standard)
      if (i<0) return type('没有匹配到本场景的动作，请换个说法。',raw)
      return choose(i,raw)
    }
    const result=resolve(raw,screen.actions)
    if (result===null) return type('没有匹配到一个明确动作，请换个说法。',raw)
    if (typeof result==='string') return open(result)
    choose(result,raw)
  }
  function talk(source) {
    if (!profile.bound || dialog || voice.busy()) return
    reader.stop()
    press.current=source
    setFeedback(null)
    voice.start()
  }
  function toggleReading() {
    setReading(!reading)
    if (reading) reader.stop()
    else reader.read(s,screen)
  }
  function send(source) {
    if (press.current===source) {
      press.current=null
      voice.release()
    }
  }
  async function toggleFull() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await document.documentElement.requestFullscreen()
    } catch {setNotice('浏览器未开放全屏功能')}
  }
  async function toggleSound() {
    if (sound) {audio.current.pause();setSound(false);return}
    try {await audio.current.play();setSound(true)}
    catch {setNotice('浏览器未能播放环境音')}
  }
  useEffect(()=>{
    try {
      // A delayed writer in another tab must not replace a newer save.
      if (lastSave.current!==undefined && localStorage.getItem(key)!==lastSave.current) {
        setStorageWarning('另一页面已更新存档。本页暂停保存，请先导出小说再刷新。')
        return
      }
      const value=JSON.stringify(record)
      localStorage.setItem(key,value)
      lastSave.current=value
      setStorageWarning('')
    } catch {
      setStorageWarning('本机存储不可用，进度仅在当前页面有效。请及时导出小说。')
    }
  },[record])
  useEffect(()=>{
    if (!feedback) return
    const t=setTimeout(()=>setFeedback(null),3800)
    return ()=>clearTimeout(t)
  },[feedback])
  useEffect(()=>{
    if (!notice) return
    const t=setTimeout(()=>setNotice(''),3500)
    return ()=>clearTimeout(t)
  },[notice])
  useEffect(()=>{
    audio.current.volume=speaking ? .04 : reading || screen.art==='inn' ? .26 : .84
  },[speaking,screen.art,reading])
  useEffect(()=>{
    const stop=()=>{if (document.hidden) reader.stop()}
    document.addEventListener('visibilitychange',stop)
    return ()=>{reader.stop();document.removeEventListener('visibilitychange',stop)}
  },[reader])
  useEffect(()=>{
    const update=()=>setFull(Boolean(document.fullscreenElement))
    document.addEventListener('fullscreenchange',update)
    return ()=>document.removeEventListener('fullscreenchange',update)
  },[])
  useEffect(()=>{
    function down(e) {
      if (dialog || e.metaKey || e.ctrlKey || e.altKey || e.isComposing) return
      if (e.key==='Escape') {voice.cancel();setMono(false);return}
      if (e.code==='Space' || e.code==='GlobalHook') {
        e.preventDefault()
        if (!e.repeat) talk('space')
        return
      }
      if (e.key==='ArrowUp'||e.key==='ArrowDown') {
        e.preventDefault()
        document.activeElement?.blur()
        move(e.key==='ArrowUp'?'prev':'next')
      }
      if (e.key==='Enter' && !e.target.closest?.('button')) {
        e.preventDefault()
        if (e.repeat) return
        if (!profile.bound) open('account')
        else choose(s.pick)
      }
      if (e.key==='/' && profile.bound) {e.preventDefault();type()}
    }
    function up(e) {if (e.code==='Space' || e.code==='GlobalHook') send('space')}
    window.addEventListener('keydown',down)
    window.addEventListener('keyup',up)
    return ()=>{window.removeEventListener('keydown',down);window.removeEventListener('keyup',up)}
  })

  const soundLabel=sound?'关闭风浪声':'开启风浪声'
  const fullLabel=full?'退出全屏':'全屏'
  const art=screen.art==='cliff'?'shore':screen.art==='tomb'?'castle':screen.art
  return <main className={'sim'+(mono?' mono':'')}>
    <audio src="/surf.m4a" loop preload="none" ref={audio}/>
    <header className="top">
      <div className="brand"><LighthouseIcon weight="fill"/><h1>风暴海岸</h1></div>
      <span className="product">Rokid AI Glasses <span>模拟器</span></span>
      <nav>
        <button className="reader" aria-label={reading?'关闭本机朗读':'开启本机朗读'} title={reading?'关闭本机朗读':'开启本机中文朗读'}
          disabled={!profile.bound || speaking} aria-pressed={reading} onClick={toggleReading}>
          {reading?<WaveformIcon/>:<ChatCircleDotsIcon/>}<span>本机</span>朗读
        </button>
        <button className="small-btn" aria-label={soundLabel} title={soundLabel} onClick={toggleSound}>
          {sound?<SpeakerHighIcon/>:<SpeakerSlashIcon/>}</button>
        <button className="small-btn" title="玩法说明" aria-label="玩法说明" onClick={()=>open('help')}><QuestionIcon/></button>
        {document.fullscreenEnabled && <button className="small-btn fullscreen" title={fullLabel} aria-label={fullLabel} onClick={toggleFull}>
          {full?<ArrowsInIcon/>:<ArrowsOutIcon/>}</button>}
        <button className="profile" onClick={()=>open('account')} aria-label={profile.bound?'微信小程序已绑定，管理账号':'微信小程序绑定'}>
          <img src="/art/traveler.webp" alt="" width="38" height="38"/>
          <span><b>{profile.name}</b><small><WechatLogoIcon weight="fill"/>{profile.bound?'小程序已绑定':'小程序未绑定'}</small></span><CaretDownIcon weight="bold"/>
        </button>
      </nav>
    </header>
    <section className={'stage art-'+art} aria-label="冒险场景"
      onWheel={e=>{
        if (e.ctrlKey || Math.abs(e.deltaY)<9 || Date.now()-wheel.current<240) return
        wheel.current=Date.now()
        move(e.deltaY>0?'next':'prev')
      }}>
      {!mono && <img key={art} src={'/art/'+art+'.webp'} className="landscape" alt=""/>}
      <div className="mobile-caption"><EyeglassesIcon/> Rokid AI Glasses · 眼镜模拟器</div>
      <Hud {...{s,profile,screen,move,choose,feedback}} speech={voice.speech} onAccount={()=>open('account')}
        chapter={book.chapters.at(-1)?.step===s.steps ? book.chapters.length : 0} onRead={()=>open('novel')}/>
      {(notice || storageWarning) && <div className="notice" role="alert">{notice || storageWarning}</div>}
    </section>
    <footer className="deck">
      <button className="side-control log-btn" disabled={!profile.bound} onClick={()=>open('journal')}>
        <BookOpenTextIcon/>冒险手记</button>
      {profile.bound ? <div className="controls">
        <button className="control" aria-label="上滑" onClick={()=>move('prev')}><kbd><ArrowUpIcon/></kbd>上滑</button>
        <button className="control" aria-label="下滑" onClick={()=>move('next')}><kbd><ArrowDownIcon/></kbd>下滑</button>
        <button className="control" aria-label="轻点确认" onClick={()=>choose(s.pick)}><kbd><KeyReturnIcon/></kbd>轻点</button>
        <button className={'press-to-talk'+(speaking?' active':'')} aria-label="按住说话，松开发送" aria-keyshortcuts="Space"
          title="按住空格或鼠标说话，释放后发送。语音可能由浏览器的在线服务处理。"
          onContextMenu={e=>e.preventDefault()}
          onPointerDown={e=>{
            if (!e.isPrimary || e.button!==0) return
            e.preventDefault()
            e.currentTarget.setPointerCapture(e.pointerId)
            talk(e.pointerId)
          }}
          onPointerUp={e=>send(e.pointerId)} onPointerCancel={()=>voice.cancel()}
          onLostPointerCapture={e=>{if(press.current===e.pointerId) voice.cancel()}}
          onClick={e=>{if (e.detail===0) type('按住空格键说话，也可以输入文字。')}}>
          {speaking?<WaveformIcon weight="bold"/>:<MicrophoneIcon weight="fill"/>}
          {speaking?(voice.speech.phase==='connect'?'连接中…':voice.speech.phase==='wait'?'识别中…':'松开发送'):'按住说话'}<kbd>空格</kbd>
        </button>
        <button className="small-btn type-btn" title="文字模拟语音  /" aria-label="文字模拟语音" onClick={()=>type()}><KeyboardIcon/></button>
      </div> : <div className="controls">等待小程序绑定</div>}
      <button className="side-control original" aria-pressed={mono} onClick={()=>setMono(v=>!v)}>
        {mono?<><ImageIcon/>场景预览</>:<><EyeglassesIcon/>眼镜原屏</>}</button>
    </footer>
    {dialog && <Modal key={dialog} title={titles[dialog]} onClose={close} wide={dialog!=='account'}>
      {dialog==='account' && <Account profile={profile} place={screen.place} onName={name=>updateProfile({name})}
        onBound={bound=>{if (!bound) writer.stop();updateProfile({bound});setReading(false);setFeedback(null)}} onClose={close}/>}
      {dialog==='type' && <TextEntry actions={screen.actions} onClose={close} onSend={submit} {...draft}/>}
      {dialog==='journal' && <Journal {...{s,profile,screen,book}} onClose={close}
        onRead={()=>open('novel')} onRestart={()=>restart(initial(s.endings))}/>}
      {dialog==='novel' && <Novel {...{book,profile,writer,storageWarning,unsaved}} onClose={close}
        onJournal={()=>open('journal')} onEdit={updatePage}/>}
      {dialog==='help' && <Guide onClose={close} cloud={__CLOUD__}/>}
    </Modal>}
  </main>
}
