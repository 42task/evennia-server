// Imported only for local development when ROKID_VOICE=1.
import RTC from 'agora-rtc-sdk-ng'
import AgoraRTM from 'agora-rtm'
import { AgoraVoiceAI, AgoraVoiceAIEvents as Events, TranscriptHelperMode, TurnStatus } from 'agora-agent-client-toolkit'
import { finalAction, manualSignal } from './turn.js'

async function api(path, body, signal) {
  const response = await fetch('/api/voice/' + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body), signal, keepalive: path === 'leave',
  })
  if (!response.ok) throw new Error('声网服务暂时不可用。')
  return response.json()
}

// The toolkit owns one global instance. Do not start the next turn while the
// previous one is still acquiring an SDK object that needs asynchronous cleanup.
let initializing = false

export function createVoiceSession({onStatus, onError} = {}) {
  const controller = new AbortController()
  const { signal } = controller
  let mic, rtc, rtm, ai, session, commands, timer, history = [], phase = 'idle'
  const leave = () => {
    if (session) api('leave', {id:session.id}).catch(() => {})
    session = null
  }
  function cancel() {
    clearTimeout(timer)
    controller.abort()
    mic?.close()
    mic = null
    ai?.unsubscribe()
    ai?.destroy()
    ai = null
    rtc?.leave().catch(() => {})
    rtm?.logout().catch(() => {})
    rtc = rtm = null
    leave()
    phase = 'closed'
  }
  function fail(message) {
    if (signal.aborted) return
    cancel()
    onError?.(message)
  }
  async function start(options) {
    if (phase !== 'idle' || initializing) throw new Error('正在准备麦克风。')
    phase = 'starting'
    initializing = true
    commands = [...options]
    timer = setTimeout(() => fail('声网连接超时。'), 18000)
    try {
      RTC.setLogLevel(4)
      mic = await RTC.createMicrophoneAudioTrack()
      signal.throwIfAborted()
      // No audio leaves the browser until SoS has been acknowledged.
      await mic.setMuted(true)
      signal.throwIfAborted()
      session = await api('session', {commands}, signal)
      const {id, appId, channel, uid, agent, userToken} = session
      signal.throwIfAborted()
      rtc = RTC.createClient({ mode:'rtc', codec:'vp8' })
      rtm = new AgoraRTM.RTM(appId, uid, { logLevel:'none', logUpload:false })
      await rtm.login({token:userToken})
      signal.throwIfAborted()
      await rtm.subscribe(channel)
      signal.throwIfAborted()
      await rtc.join(appId, channel, userToken, Number(uid))
      signal.throwIfAborted()
      await rtc.publish([mic])
      signal.throwIfAborted()
      ai = await AgoraVoiceAI.init({
        rtcEngine:rtc, rtmEngine:rtm, renderMode:TranscriptHelperMode.TEXT, enableLog:false,
      })
      signal.throwIfAborted()
      ai.on(Events.AGENT_ERROR, () => fail('声网处理失败，请检查服务配置。'))
      ai.on(Events.AGENT_MANUAL_EOS, () => fail('说话时间过长，请重试。'))
      ai.on(Events.TRANSCRIPT_UPDATED, lines => {
        history = lines
        const words = lines.filter(row => row.metadata?.object === 'user.transcription').map(row=>row.text).join('')
        if (words && !signal.aborted) onStatus?.(words)
      })
      ai.subscribeMessage(channel)
      await api('join', {id}, signal)
      signal.throwIfAborted()
      await manualSignal(ai, agent, 'manualSOS', Events.USER_MANUAL_SOS, signal)
      signal.throwIfAborted()
      await mic.setMuted(false)
      signal.throwIfAborted()
      clearTimeout(timer)
      timer = setTimeout(() => fail('请在 20 秒内说完。'), 20000)
      phase = 'recording'
    } catch {
      const aborted = signal.aborted
      cancel()
      if (aborted) throw signal.reason
      throw new Error('声网语音未能启动，请检查麦克风权限和服务配置。')
    } finally {
      initializing = false
    }
  }
  async function stop() {
    if (phase !== 'recording') throw new Error('请等到麦克风就绪后再说话。')
    phase = 'sending'
    clearTimeout(timer)
    timer = setTimeout(() => fail('声网识别超时。'), 15000)
    try {
      const {agent} = session
      // Mute immediately on release. Never subscribe to or play remote audio.
      const [turnId] = await Promise.all([
        manualSignal(ai, agent, 'manualEOS', Events.USER_MANUAL_EOS, signal),
        mic.setMuted(true),
      ])
      signal.throwIfAborted()
      return await new Promise((resolve, reject) => {
        signal.addEventListener('abort', () => reject(signal.reason), {once:true})
        const check = lines => {
          const result = finalAction(lines, agent, turnId, commands, TurnStatus.END)
          if (result) resolve(result)
        }
        ai.on(Events.TRANSCRIPT_UPDATED, check)
        check(history)
      })
    } finally { cancel() }
  }
  return { start, stop, cancel }
}
