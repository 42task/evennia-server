import {useEffect,useRef,useState} from 'react'
import {writingRequest} from './novel'

// Consent and in-flight work live only in this tab. Neither restoring a save
// nor mounting twice in StrictMode can spend model credits.
export function useNovelist(onWritten) {
  const [enabled,setEnabled]=useState(false)
  const [auto,setAuto]=useState(false)
  const [states,setStates]=useState(new Map())
  const jobs=useRef(new Map())
  useEffect(()=>{
    if (!import.meta.env.DEV) return
    const controller=new AbortController()
    fetch('/api/novel/status',{signal:controller.signal})
      .then(res=>res.ok && res.json()).then(body=>setEnabled(body?.enabled===true))
      .catch(()=>{})
    return ()=>controller.abort()
  },[])

  function setStatus(page,value) {
    setStates(old=>{
      const next=new Map(old)
      if (value) next.set(page,value)
      else next.delete(page)
      return next
    })
  }
  async function write(chapters,page) {
    const payload=writingRequest(chapters,page)
    if (!enabled || !payload || jobs.current.has(page)) return
    const controller=new AbortController()
    jobs.current.set(page,controller)
    setStatus(page,'writing')
    const timer=setTimeout(()=>controller.abort(),30000)
    try {
      const response=await fetch('/api/novel/chapter',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify(payload),signal:controller.signal
      })
      if (!response.ok) throw Error(response.status===429?'busy':'unavailable')
      const {title,text}=await response.json()
      if (typeof title!=='string' || !title.trim() || title.length>24 ||
          typeof text!=='string' || text.length<80 || text.length>1000) throw Error()
      if (jobs.current.get(page)!==controller) return
      setStatus(page,'')
      onWritten(page,title,text)
    } catch (err) {
      if (jobs.current.get(page)===controller) setStatus(page,err.message==='busy'?'busy':'failed')
    } finally {
      clearTimeout(timer)
      if (jobs.current.get(page)===controller) jobs.current.delete(page)
    }
  }
  function start(chapters) {
    if (!enabled || auto) return
    setAuto(true)
    chapters.forEach(page=>write(chapters,page))
  }
  function stop() {
    setAuto(false)
    // Already requested chapters still belong to the book where they began.
    setStates(old=>new Map([...old].filter(([,status])=>status==='writing')))
  }
  return {enabled,auto,states,start,stop,write}
}
