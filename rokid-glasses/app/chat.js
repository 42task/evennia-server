// Native WHIP setup adapted from YodaOS Project's AIUI demo (MIT, LICENSE.txt).
// Only a deliberate hold on the voice-room page can enable the local track.
// Movement, reconnection and token rotation always start muted.
const valid = key => typeof key==='string' && /^sc_[a-f0-9]{32}$/.test(key)
function release(fn) {try { fn()?.catch?.(()=>{}) } catch {}}
function stop(stream) {stream?.getTracks().forEach(t=>release(()=>t.stop()))}
function drop(t) { if(t!=null)clearTimeout(t) }

export function createChat({ticket,notify,host=globalThis}) {
  let enabled=false, key=null, current=null, phase='off', reason='', transmitting=false
  const state=()=>({enabled,phase,reason,transmitting})
  function update(status,text='') {phase=status;reason=text;notify()}
  function mute() {
    if (current?.track) {
      try { current.track.enabled=false } catch { stop(current.stream) }
    }
    if (transmitting) {
      transmitting=false
      drop(current?.cutoff)
      notify()
    }
  }
  function stopMedia() {
    const old=current
    if (!old)return
    mute()
    current=null
    drop(old.refresh)
    drop(old.cutoff)
    drop(old.timer)
    old.controller.abort()
    stop(old.stream)
    release(()=>old.context?.close())
    release(()=>old.whip?.close())
  }
  function fail(session,msg) {
    if (current!==session)return
    stopMedia()
    enabled=false
    update('error',msg)
  }
  async function start() {
    stopMedia()
    if(!enabled)return update('off')
    if(!key)return update('paused','此处不能语聊')
    const own=current={controller:new AbortController(),sources:[]}
    update('joining')
    const signal=own.controller.signal
    const active=()=>current===own && !signal.aborted
    own.timer=setTimeout(()=>fail(own,'语音连接超时'),24000)
    try {
      const lease=await ticket(key)
      if(!active())return
      if (!lease || !valid(lease.channel) || lease.channel!==key ||
        !Number.isInteger(lease.uid) || lease.uid<1 || lease.uid>4294967294 ||
        typeof lease.baseURL!=='string' || !/^https:\/\/([a-z]{2,4})-webrtc-whip\.\1\.sd-rtn\.com$/.test(lease.baseURL) ||
        typeof lease.token!=='string' || !/^[A-Za-z0-9._-]+$/.test(lease.token) ||
        !Number.isInteger(lease.ttl) || lease.ttl<45 || lease.ttl>600)
        return fail(own,'语音房暂不可用')
      if (!host.WHIPSession || !host.AudioContext || !host.navigator?.mediaDevices?.getUserMedia)
        return fail(own,'此固件不支持语音房')
      const context=own.context=new host.AudioContext()
      await context.resume()
      if(!active())return
      const url=lease.baseURL+'/pub/'+key+'?stringuid=aiui-'+lease.uid+'&Uid='+lease.uid+'&duplex=true'
      const whip=own.whip=new host.WHIPSession(url,{
        rtcConfiguration:{bundlePolicy:'max-bundle'},mediaMode:'duplex',
        response:{acceptedStatuses:'any-2xx',requireLocation:false,requireContentType:false},
        authorization:async()=> 'Bearer '+lease.token
      })
      const pc=whip.peerConnection
      const received=new Set()
      pc.addEventListener('track',e=>{
        if(!active()||e.track?.kind!=='audio')return
        try {
          const stream=e.streams?.[0]||new host.MediaStream([e.track])
          if(received.has(stream))return
          received.add(stream)
          const source=context.createMediaStreamSource(stream)
          source.connect(context.destination)
          own.sources.push(source)
        }catch{fail(own,'无法播放同伴语音')}
      })
      const check=()=>{
        if (active() && [pc.connectionState,pc.iceConnectionState].some(s=>['failed','closed','disconnected'].includes(s)))fail(own,'语音连接中断')
      }
      pc.addEventListener('connectionstatechange',check)
      pc.addEventListener('iceconnectionstatechange',check)
      const stream=await host.navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}})
      if(!active()){stop(stream);return}
      own.stream=stream
      const track=own.track=stream.getAudioTracks()[0]
      if (!track||track.readyState==='ended')return fail(own,'麦克风不可用')
      track.enabled=false
      track.addEventListener?.('ended',()=>fail(own,'麦克风已关闭'))
      pc.addTransceiver(track,{direction:'sendrecv',streams:[stream]})
      await whip.connect({signal,timeout:10000})
      if(!active())return
      await whip.waitForConnection({signal,timeout:10000})
      if(!active())return
      drop(own.timer)
      own.refresh=setTimeout(()=>{if(active())start()},(lease.ttl-30)*1000)
      update('ready')
    }catch(e) {
      fail(own,e?.status===503?'声网语音房尚未开通':e?.name==='NotAllowedError'?'请允许麦克风访问':'语音房连接失败')
    }
  }
  function setRoom(next) {
    const k=valid(next)?next:null
    if(k===key)return
    key=k
    if(enabled)start()
  }
  function talk() {
    if(!enabled||!current||phase!=='ready'||transmitting)return false
    if(current.track.readyState==='ended'){fail(current,'麦克风已关闭');return false}
    try {current.track.enabled=true} catch {fail(current,'麦克风无法开启');return false}
    transmitting=true
    current.cutoff=setTimeout(mute,20000)
    notify()
    return true
  }
  function close(){enabled=false;stopMedia();update('off')}
  return {state,setRoom,join(){enabled=true;return start()},close,mute,talk}
}
