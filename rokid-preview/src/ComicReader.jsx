import {useEffect,useState} from 'react'
import {ArrowLeftIcon, ArrowUpIcon, DownloadSimpleIcon, WarningCircleIcon} from '@phosphor-icons/react'
import {drawComic} from './drawComic'
import {planComic} from './comicPlan'
import {chapterNo} from './novel'
import './comic.css'

// The original thirteen-step playable route has a dedicated, edited
// adaptation. Personal chapters use their own prose and actual route instead.
export const firstIssue={
  title:'桥板翻起时，风声灌满耳孔',
  frames:[
    {art:'coast',caption:'我本想一口气冲过去。'},
    {art:'dash',effect:'咔嚓',caption:'脚下却忽然空了。'},
    {art:'fall',caption:'我砸在半崖的石台上。\n碎石硌进手肘，整条左臂都麻了。'},
    {art:'chain',caption:'我攥住铁链，一寸寸爬回崖顶的古井。'},
    {art:'tree',caption:'我爬上老树，隔着湿漉漉的枝桠，\n看见河对岸有一扇亮着灯的窗。'},
    {art:'inn',caption:'我向掌柜打听去古堡的路。'},
    {art:'keeper',speech:['「要是遇见守卫，','你就说……」'],caption:'我来换你守夜。'},
    {art:'tea',caption:'一口热茶下去，手指又有了知觉。'},
    {art:'sword',caption:'我从木桶里抽出一柄铁剑。\n剑鞘上的皮带，倒还结实。'},
    {art:'strap',effect:'咔哒',caption:'第二次上桥，我没急着迈步。'},
    {art:'cross',caption:'皮带扣住桥索。\n我侧过身，一寸一寸地挪。'},
    {art:'eastBelt',caption:'靴底刚踩上东岸的泥，\n最后一块桥板就落了下去。',after:'门楼里透出幽蓝的光。\n皮带还绕在索上。'}
  ]
}

export function ComicReader({page,index=0,onBack,standalone=false}) {
  const [files,setFiles]=useState([])
  const [failed,setFailed]=useState(false)
  const [retry,setRetry]=useState(0)
  const title=page?.title || firstIssue.title
  const label=chapterNo(index)
  const back=standalone?'进入冒险':'返回小说'
  useEffect(()=>{
    const urls=[]
    let active=true
    setFailed(false)
    const frames=page ? planComic(page) : firstIssue.frames
    // Let an immediate unmount (including Strict Mode) cancel the render.
    Promise.resolve().then(()=>active && drawComic({title,label,frames,special:!page})).then(parts=>{
      if (!active) return
      setFiles(parts.map(({blob,description})=>{
        const url=URL.createObjectURL(blob)
        urls.push(url)
        return {url,description}
      }))
    }).catch(()=>{if (active) setFailed(true)})
    return ()=>{active=false;urls.forEach(url=>URL.revokeObjectURL(url))}
  },[page,title,label,retry])
  const filename='风暴海岸·'+label+'·'+title.replace(/[\\/:*?"<>|]/g,'')
  const save=(file,i)=> <a key={file.url} href={file.url} download={filename+(files.length>1?'-'+(i+1):'')+'.jpg'}>
    <DownloadSimpleIcon/>{files.length===1?'保存长图':'保存第 '+(i+1)+' 张'}
  </a>
  return <section className={'comic-reader'+(standalone?' webtoon':'')} aria-label={title+' · 条漫'}>
    <div className="comic-toolbar">
      <button onClick={onBack}><ArrowLeftIcon/>{back}</button>
      <span>{page?label+' · 条漫':'第一章 · 试读'}</span>
      {files.length===1?save(files[0],0):<span>{files.length?files.length+' 张长图':''}</span>}
    </div>
    {!files.length && <div className="comic-wait" role="status">
      {failed?<><WarningCircleIcon/>画面加载失败<button onClick={()=>setRetry(n=>n+1)}>重试</button></>:'正在排版条漫…'}
    </div>}
    {files.map((file,i)=><div className="comic-part" key={file.url}>
      <img src={file.url} alt={file.description}/>
      {files.length>1 && save(file,i)}
    </div>)}
    {files.length>0 && <div className="comic-foot">
      <button onClick={e=>(e.currentTarget.closest('dialog') || window).scrollTo(0,0)}><ArrowUpIcon/>回到开头</button>
      <button onClick={onBack}>{back}</button>
    </div>}
  </section>
}
