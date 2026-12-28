import {useEffect,useRef,useState} from 'react'
import {
  ArrowLeftIcon, BookOpenTextIcon, CaretRightIcon, DownloadSimpleIcon, FeatherIcon,
  PencilSimpleIcon, SparkleIcon, XIcon, BookOpenIcon
} from '@phosphor-icons/react'
import {chapterNo,manuscript} from './novel'
import {facts} from './novelEvents'
import {ComicReader} from './ComicReader'
import './novel.css'

export function BookLink({book,onOpen}) {
  const total=book.chapters.length
  return <button className="book-link" onClick={onOpen}>
    <FeatherIcon size={23}/>
    <span><strong>我的小说</strong><small>{total ? '已写 '+total+' 章 · '+book.chapters.at(-1).title :
      '随冒险自动分章'+(book.archive.length?' · 查看往期':' · 可与 AI 共创')}</small></span>
    <CaretRightIcon/>
  </button>
}

function download(pages,name) {
  const blob=new Blob(['\uFEFF',manuscript(pages,name)],{type:'text/plain;charset=utf-8'})
  const link=document.createElement('a')
  link.href=URL.createObjectURL(blob)
  link.download='风暴海岸·'+pages[0].title.replace(/[\\/:*?"<>|]/g,'')+'.txt'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}

function EditChapter({page,onCancel,onSave,unsaved}) {
  const [title,setTitle]=useState(page.title)
  const [text,setText]=useState(page.text)
  const changed=title!==page.title || text!==page.text
  useEffect(()=>{
    if (!changed) return
    unsaved.current=true
    const warn=e=>{e.preventDefault();e.returnValue=true}
    window.addEventListener('beforeunload',warn)
    return ()=>{unsaved.current=false;window.removeEventListener('beforeunload',warn)}
  },[changed,unsaved])
  return <form className="chapter-form" onSubmit={e=>{
    e.preventDefault()
    if (title.trim() && text.trim()) onSave(title.trim(),text.trim())
  }}>
    <label>章名<input value={title} maxLength={40} onChange={e=>setTitle(e.target.value)}/></label>
    <label>正文<textarea value={text} maxLength={3000} onChange={e=>setText(e.target.value)}/></label>
    <p>只保存在本机。AI 不会改写你编辑过的章节。</p>
    <div className="split"><button type="button" className="secondary" onClick={()=>{
      if (!changed || window.confirm('放弃这次修改吗？')) onCancel()
    }}>取消</button>
      <button className="primary" disabled={!title.trim()||!text.trim()}>保存修改</button></div>
  </form>
}

function Coauthor({writer,pages,page}) {
  const [confirm,setConfirm]=useState(false)
  const status=writer.states.get(page)
  const closed=['ending','lost'].includes(pages.at(-1)?.kind)
  const available=pages.filter(p=>p.source==='local' && writer.states.get(p)!=='writing').length
  if (!writer.enabled) return <p className="note">当前使用本地初稿。可在配置好 DeepSeek 的本机开发版开启 AI 共创。</p>
  if (writer.auto) return <div className="coauthor">
    <div><SparkleIcon/><span>{closed?'本局 AI 共创已开启':'新章由 DeepSeek 自动撰写'}</span>
      <button onClick={writer.stop}>停止自动写作</button></div>
    {status && status!=='writing' && <p role="status">{status==='busy'?'请求较多，请稍后再试。':'AI 暂时没写完，已保留初稿。'}
      <button onClick={()=>writer.write(pages,page)}>重试本章</button></p>}
  </div>
  if (closed && !available) return null
  return <div className="coauthor">
    {confirm ? <>
      <strong>本局由你和 DeepSeek 合写</strong>
      <p>{available>0 && '现在将为 '+available+' 章本地初稿生成新稿。'}{!closed && '之后每到新章节都会自动写一次。'}按量计费，重试另计。点「停止自动写作」、刷新或重开才会停止，已发出的请求仍可能计费。</p>
      <p>只发送本局剧情事件，包括前章的经历。写作模型不会收到昵称、语音或手写内容。</p>
      <div className="split"><button className="secondary" onClick={()=>setConfirm(false)}>取消</button>
        <button className="primary" onClick={()=>{setConfirm(false);writer.start(pages)}}>确认开启</button></div>
    </> : <div><SparkleIcon/><span>让 AI 写下你的选择</span>
      <button onClick={()=>setConfirm(true)}>开启 AI 共创</button></div>}
  </div>
}

export function Novel({book,profile,writer,onClose,onJournal,onEdit,unsaved,storageWarning}) {
  const [volume,setVolume]=useState(0)
  const [index,setIndex]=useState(Math.max(0,book.chapters.length-1))
  const [editing,setEditing]=useState(false)
  const [comic,setComic]=useState(null)
  const reader=useRef(null)
  const scroll=useRef(0)
  const pages=volume===0?book.chapters:book.archive[volume-1]
  const page=pages[index]
  const writing=writer.states.get(page)==='writing'
  const source={local:'本地初稿',ai:'DeepSeek 共创',edited:'玩家修订'}
  function showComic(selected) {
    const modal=reader.current.closest('dialog')
    scroll.current=modal.scrollTop
    modal.scrollTop=0
    setComic({page:selected,index:selected?index:0})
  }
  function hideComic() {
    setComic(null)
    requestAnimationFrame(()=>{if (reader.current) reader.current.closest('dialog').scrollTop=scroll.current})
  }
  if (comic) return <ComicReader {...comic} onBack={hideComic}/>
  return <section ref={reader} className="sheet novel">
    <div className="novel-cover">
      <div className="novel-top">
        <button onClick={onJournal} aria-label="返回冒险手记"><ArrowLeftIcon/>冒险手记</button>
        <button aria-label="关闭小说" onClick={onClose}><XIcon size={20}/></button>
      </div>
      <h2>风暴海岸</h2><div className="byline">{profile.name}的冒险</div>
    </div>
    {storageWarning && <p className="error" role="alert">{storageWarning}</p>}
    {editing ? <EditChapter page={page} unsaved={unsaved} onCancel={()=>setEditing(false)} onSave={(title,text)=>{
      if (title!==page.title || text!==page.text) onEdit(page,title,text)
      setEditing(false)
    }}/> : <>
      {book.archive.length>0 && <select className="volume" aria-label="选择旅程" value={volume}
        onChange={e=>{
          const v=Number(e.target.value)
          setVolume(v)
          setIndex(Math.max(0,(v===0?book.chapters:book.archive[v-1]).length-1))
        }}>
        <option value={0}>本次旅程</option>
        {book.archive.map((chapters,i)=><option key={i} value={i+1}>往前 {i+1} 局 · {chapters[0].title} · {chapters.length} 章</option>)}
      </select>}
      {page ? <>
        <div className="chapter-tabs" aria-label="章节">
          {pages.map((_,i)=><button key={i} aria-pressed={i===index} onClick={()=>setIndex(i)}>{chapterNo(i)}</button>)}
          <span role="status">{writing?'AI 写作中…':source[page.source]}</span>
        </div>
        <button className="comic-link" disabled={writing} onClick={()=>showComic(page)}>
          <BookOpenIcon size={19}/>{writing?'写完后可生成条漫':'生成本章条漫'}
        </button>
        <article key={index+'-'+volume}>
          <h3>{page.title}</h3>
          {page.text.split(/\n+/).map((p,i)=><p key={i}>{p}</p>)}
          <details>
            <summary>本章足迹 · 写到第 {page.step} 步</summary>
            <ol>{page.events.map((event,i)=><li key={i}>{facts[event]}</li>)}</ol>
          </details>
        </article>
        <div className="novel-tools">
          <button disabled={writing} onClick={()=>setEditing(true)}><PencilSimpleIcon/>编辑本章</button>
          <button onClick={()=>download(pages,profile.name)}><DownloadSimpleIcon/>
            {pages.some(p=>writer.states.get(p)==='writing')?'导出当前稿':'导出全书'}</button>
        </div>
      </> : <div className="prologue">
        <BookOpenTextIcon size={29}/><h3>等你写下第一章</h3>
        <p>同一座吊桥，有人听风等了一刻，有人摔下去两次。你怎样走过它，故事就怎样开篇。</p>
        <p>第一次过桥、走进古墓和旅程结束时，手记会自动添上一章。即使中途力竭，也会留下自己的故事。</p>
        <button className="comic-link" onClick={()=>showComic(null)}><BookOpenIcon size={19}/>试读条漫《风暴海岸》</button>
      </div>}
      {volume===0 && <Coauthor {...{writer,pages,page}}/>}
      <button className="primary" onClick={onClose}>回到冒险</button>
    </>}
  </section>
}
