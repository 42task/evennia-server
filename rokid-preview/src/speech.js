export const idle = { phase:'idle', words:'' }

const errors = {
  'no-speech':'没有听清，请再试一次或输入文字。',
  'audio-capture':'麦克风不可用，请检查设备或输入文字。',
  'not-allowed':'未获得麦克风权限，可以输入文字继续。',
  'service-not-allowed':'浏览器未开启语音识别，可以改用文字。',
  network:'语音服务未连接，可以输入文字继续。'
}

// A turn can finish before the button is released. Save the final result
// temporarily and execute it once, only after release. Cancel on lost focus.
export function createSpeech({Speech,createVoiceSession,onError,onSend,setSpeech}) {
  let active = null
  function cancel() {
    const turn = active
    if (!turn) return
    active = null
    clearTimeout(turn.timeout)
    setSpeech(idle)
    turn.recognition?.abort()
    turn.cloud?.cancel()
  }
  function fail(turn, message) {
    if (turn !== active) return
    cancel()
    onError(message, turn.words)
  }
  function complete(turn) {
    if (turn !== active || !turn.released || !turn.ended) return
    if (!turn.final) return fail(turn, errors['no-speech'])
    cancel()
    onSend(turn.final)
  }
  function start(commands) {
    if (active) return
    if (!createVoiceSession && !Speech) return onError('当前浏览器不支持语音识别，请输入你想说的话。')
    const turn = {words:'', final:'', ended:false, released:false}
    active = turn
    setSpeech({phase:'connect',words:''})
    try {
      if (createVoiceSession) {
        const offline = () => fail(turn,'声网语音连接中断，请检查配置或改用文字。')
        turn.cloud=createVoiceSession({onStatus:words=>{
          if (turn!==active) return
          turn.words=words
          setSpeech({phase:turn.released?'wait':'listen',words})
        },onError:offline})
        turn.timeout=setTimeout(offline,18000)
        turn.cloud.start(commands).then(()=>{
          if (active!==turn) return
          clearTimeout(turn.timeout)
          turn.ready=true
          turn.timeout=setTimeout(()=>fail(turn,'请用一句短话重试。'),20000)
          setSpeech({phase:'listen',words:turn.words})
        }).catch(offline)
        return
      }
      const rec = turn.recognition = new Speech()
      rec.lang = 'zh-CN'
      rec.interimResults = true
      rec.continuous = true
      rec.onstart=()=>{if (active===turn && !turn.released) setSpeech({phase:'listen',words:''})}
      rec.onresult = event => {
        if (active !== turn) return
        const results=Array.from(event.results)
        const phrase = list => list.map(result=>result[0].transcript).join('').trim()
        turn.words = phrase(results)
        turn.final = results.every(result=>result.isFinal) ? turn.words : ''
        setSpeech({phase:turn.released?'wait':'listen',words:turn.words})
      }
      rec.onerror = e => fail(turn, errors[e.error] || '识别中断，可以输入文字重试。')
      rec.onend = () => {turn.ended=true; complete(turn)}
      turn.timeout = setTimeout(()=>fail(turn, '说话超过 20 秒，请用一句短话试试。'),20000)
      rec.start()
    } catch { fail(turn, '语音识别无法启动，可以输入文字继续。') }
  }
  function release() {
    const turn = active
    if (!turn || turn.released) return
    turn.released=true
    setSpeech({phase:'wait',words:turn.words})
    clearTimeout(turn.timeout)
    if (turn.cloud) {
      if (!turn.ready) return fail(turn,'连接尚未就绪。请按住，等到出现「正在聆听」再说话。')
      turn.timeout=setTimeout(()=>fail(turn,'声网识别超时，请重试。'),18000)
      turn.cloud.stop().then(({transcript,command})=>{
        if (active!==turn) return
        cancel()
        onSend(transcript || '',command || '')
      }).catch(()=>fail(turn,'未收到有效指令，可以改用文字。'))
      return
    }
    turn.timeout = setTimeout(()=>fail(turn,'识别超时，请重试。'),5500)
    if (turn.ended) complete(turn)
    else {
      try { turn.recognition.stop() } catch { fail(turn,errors['no-speech']) }
    }
  }
  return {start,release,cancel,busy:()=>Boolean(active)}
}
