// The device bearer is only presented to the fixed game login route.
// Play tokens are never persisted or passed to the view.
const origin = 'https://g.4mr.cn/mud/mini/'
const token = t => typeof t === 'string' && /^[0-9a-f]{64}$/.test(t)
const short = s => typeof s === 'string' && s.length>0 && s.length<=80 && !/[\x00-\x1f\x7f]/.test(s)
const validList = (v,max) => Array.isArray(v) && v.length<=max && v.every(short)
export function isRoom(r) {
  return !!r && short(r.name) && short(r.place) && validList(r.actions, 64) &&
    (r.players===null || validList(r.players,256)) &&
    (r.hp==null || Number.isFinite(r.hp)) && (r.maxHp==null || Number.isFinite(r.maxHp))
}
const error = status => ({
  401:'请重新验证眼镜绑定',403:'请核对微信绑定和手机号',404:'多人服务尚未开放',
  409:'角色已离线或在另一端登录',429:'操作频繁，稍后再试'
}[status] || '与服务器的连接已断开')

export function createPortal({onText,onRoom,onError,onNotice,request = globalThis.fetch}) {
  let closed = false, session = '', after = 0, sending = false
  const pending = new Set()
  async function post(action,bearer,body,ms) {
    const controller = new AbortController()
    pending.add(controller)
    let timer
    try {
      const timeout = new Promise((_,reject) => {
        timer = setTimeout(() => {controller.abort(); reject(Error())},ms)
      })
      const run = async () => {
        const r = await request(origin+action,{method:'POST',signal:controller.signal,timeout:ms,
          redirect:'error',cache:'no-store',credentials:'omit',
          headers:{'Content-Type':'application/json','Authorization':'Bearer '+bearer},body:JSON.stringify(body)})
        if (!r.ok) throw {status:r.status}
        return r.json()
      }
      return await Promise.race([run(),timeout])
    } finally {
      if (timer!=null) clearTimeout(timer)
      pending.delete(controller)
    }
  }
  function close() {
    if (closed) return
    closed = true
    pending.forEach(controller => controller.abort())
    if (session) post('close',session,{},3000).catch(()=>{})
    session = ''
  }
  function fail(e) {
    if (closed) return
    close()
    onError(error(e?.status))
  }
  async function poll() {
    try {
      while (!closed) {
        const packet = await post('poll',session,{after},19000)
        if (closed) return
        if (!Array.isArray(packet?.messages) || packet.messages.length>64) throw Error()
        for (const event of packet.messages) {
          if (!Number.isSafeInteger(event?.id) || event.id<1) throw Error()
          if (event.id<=after) continue
          if (event.id!==after+1) throw Error()
          after=event.id
          if (isRoom(event.room)) onRoom(event.room)
          else if (typeof event.text==='string' && event.text.length<=16384) onText(event.text)
          else throw Error()
          if (closed) return
        }
      }
    } catch(e) { fail(e) }
  }
  async function connect(credential) {
    if (closed || session) return
    if (!token(credential)) return fail({status:401})
    try {
      const data = await post('glasses',credential,{},17000)
      if (!token(data?.token)) throw Error()
      if (closed) { post('close',data.token,{},3000).catch(()=>{}); return }
      session=data.token
      poll()
    } catch(e) { fail(e) }
  }
  async function send(text) {
    if (closed || !session || sending) return false
    sending = true
    try {
      const result = await post('send',session,{text},8000)
      if (!result?.ok) throw Error()
      return true
    } catch(e) {
      if (!closed) {
        if (e?.status===401 || e?.status===409) fail(e)
        else if (e?.status===429) onNotice(error(429))
        else onNotice(e?.status?'该行动暂不可用':'结果未知，请先查看消息')
      }
      return false
    } finally { sending=false }
  }
  async function ticket(roomKey) {
    if (closed || !session) throw Error()
    return post('voice',session,{roomKey},8000)
  }
  return {connect,send,close,ticket}
}
