import {useEffect,useRef,useState} from 'react'
import {ArrowCounterClockwiseIcon, ArrowRightIcon, BookOpenTextIcon, CheckCircleIcon, KeyboardIcon, MicrophoneIcon, XIcon} from '@phosphor-icons/react'
import {endings,tombs,weapon} from './game'
import {resolve} from './intent'
import {BookLink} from './NovelReader'

export function Modal({children,title,onClose,wide=false}) {
  const ref=useRef(null)
  useEffect(()=>{
    const node=ref.current
    node.showModal()
    node.querySelector('input')?.focus()
    return ()=>node.close()
  },[])
  return <dialog ref={ref} aria-label={title} className={wide?'modal wide':'modal'}
    onCancel={e=>{e.preventDefault();onClose()}}
    onClick={e=>{if (e.target===ref.current) onClose()}}>
    <div>{children}</div>
  </dialog>
}

function Sheet({children,icon,title,onClose}) {
  return <section className="sheet">
    <header><h2>{icon}{title}</h2><button onClick={onClose} className="small-btn" aria-label="关闭"><XIcon size={21}/></button></header>
    {children}
  </section>
}

export function Guide({onClose,cloud}) {
  return <Sheet icon={<MicrophoneIcon/>} title="语音冒险指南" onClose={onClose}>
    <h3>找到古墓中的神剑</h3>
    <p>过吊桥，记住方尖碑上的画像，选对墓门。遇到守卫时，你的选择将决定结局。路上也可以去客栈打听消息。</p>
    <h3>按住说，松开发送</h3>
    <p>按住空格或麦克风模拟按住镜腿。等麦克风就绪，说一句话再松开，例如「帮我看看树下那块牌子」。每次只执行一个当前可用的动作。</p>
    <p>{cloud?'本次使用声网和 MiniMax 解析语音，按住说话时会向云服务发送语音，云端可能产生转写、模型和合成费用。':'当前使用浏览器中文语音识别和本地指令匹配。浏览器可能会将语音发往其识别服务。'}请勿说出敏感信息。</p>
    <h3>用本机朗读反馈</h3>
    <p>点顶部「朗读」，用本机中文语音读出地点和故事。下一次按住说话会打断朗读。风浪声可以单独开关。</p>
    <h3>写成自己的小说</h3>
    <p>在「冒险手记」打开「我的小说」。过桥、抵达古墓和旅程结束都会自动成章。可编辑正文、导出全书或点「生成本章条漫」保存长图。尚未成章时可以先试读条漫。</p>
    <h3>安静时也能玩</h3>
    <p>点击选项，或上下滑动切换、轻点确认。键盘用 ↑ ↓ 和回车。点键盘图标可输入口语。点「眼镜原屏」查看单绿画面。</p>
    <p className="note">浏览器模拟版 · 微信账号、剧情与存档均为本机演示。彩色场景仅用于预览。</p>
    <button className="primary" onClick={onClose}>回到冒险</button>
  </Sheet>
}

export function TextEntry({actions,onClose,onSend,prefill,message}) {
  const [draft,setDraft]=useState(prefill || '')
  const intent=resolve(draft,actions)
  const command=typeof intent==='number'?actions[intent].command:intent==='journal'?'冒险手记':intent==='help'?'帮助':''
  const [error,setError]=useState(message)
  const field=useRef(null)
  useEffect(()=>{field.current?.focus();field.current?.select()},[])
  return <Sheet title="文字模拟语音" icon={<KeyboardIcon/>} onClose={onClose}>
    {error && <p className="error" role="status">{error}</p>}
    <form onSubmit={e=>{
      e.preventDefault()
      if (intent===null) return setError('没听懂这个动作，试试下面的说法。')
      onSend(draft)
    }}>
      <label htmlFor="say">你想做什么？</label>
      <input id="say" autoComplete="off" ref={field} placeholder={'我想'+actions[0].title} value={draft} maxLength={80}
        onChange={e=>{setDraft(e.target.value);setError('')}}/>
      <div className="translation" aria-live="polite"><ArrowRightIcon/>标准指令 <strong>{command || (draft?'未匹配':'等待输入')}</strong></div>
      <div className="samples">{actions.map(a=><button type="button" key={a.command} onClick={()=>{setDraft('我想'+a.title);setError('');field.current?.focus()}}>{a.title}</button>)}</div>
      <p className="note">本地解析，每次输入一个动作。也可以说「打开背包」或「帮助」。</p>
      <button className="primary" disabled={!draft.trim()}>发送指令</button>
    </form>
  </Sheet>
}

export function Journal({s,profile,screen,book,onRead,onRestart,onClose}) {
  const [confirm,setConfirm]=useState(false)
  return <Sheet title="冒险手记" icon={<BookOpenTextIcon/>} onClose={onClose}>
    {confirm ? <>
      <h3>从风暴海崖重新出发？</h3><p>将清空当前路线和装备，保留已收集的结局和绑定状态。已成章的小说在本机保留最近五局。</p>
      <div className="split"><button className="secondary" onClick={()=>setConfirm(false)}>取消</button><button className="primary" onClick={onRestart}>重新开始</button></div>
    </> : <>
      <div className="journal-profile"><img src="/art/traveler.webp" alt="" width="52" height="52"/>
        <div><strong>{profile.name}</strong><p>{screen.place} · {s.steps} 步 · 体力 {s.hp}/3 · {weapon(s)}</p></div></div>
      <BookLink book={book} onOpen={onRead}/>
      <h3>线索与装备</h3>
      <ul className="clues">
        {!s.sign&&!s.inn&&!s.clue&&!s.relic && <li>传说古堡里藏着神兵。先去树下读读木牌。</li>}
        {s.sign && <li>木牌上写着「凡铁难伤守卫，神兵长眠墓中。」</li>}
        {s.told && <li>掌柜说过「我来换你守夜。」</li>}
        {s.sword && <li>临河客栈的铁剑附有一条结实的剑带。</li>}
        {s.clue && <li>方尖碑的画像 · {tombs[s.seal][1]}</li>}
        {s.relic && <li>雷鸣阔剑 · 公主留下的神兵</li>}
      </ul>
      <h3>结局收集　{s.endings.length} / 3</h3>
      <div className="trophies">{Object.entries(endings).map(([k,v])=><span key={k}>{s.endings.includes(k)?<><CheckCircleIcon/>{v}</>:'未解锁'}</span>)}</div>
      <h3>足迹</h3>
      <ol className="history">
        {s.log.length===0?<li>从风暴海崖出发</li>:s.log.slice().reverse().map((row,i)=><li key={i}><span>{row.from}</span><b>{row.cmd}</b><ArrowRightIcon size={14}/>{row.to}</li>)}
      </ol>
      <div className="split"><button className="secondary" onClick={()=>setConfirm(true)}><ArrowCounterClockwiseIcon/>重新开始</button><button className="primary" onClick={onClose}>继续冒险</button></div>
    </>}
  </Sheet>
}
