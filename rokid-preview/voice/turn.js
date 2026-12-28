// The SDK emits the complete conversation on every update. TEXT mode always
// reports item.status as END, including partial text. Use metadata.turn_status.
export function finalAction(history, agent, turnId, commands, end) {
  const same = history.filter(item => turnId == null || item.turn_id === turnId)
  const answer = same.find(item => item.uid === agent &&
    item.metadata?.object === 'assistant.transcription' && item.metadata.turn_status === end)
  if (!answer) return
  const transcript = same.filter(item => item.metadata?.object === 'user.transcription' &&
    item.metadata.final && item.turn_id === answer.turn_id).map(item => item.text).join('').trim()
  const candidate = answer.text.trim()
  return { transcript, command: transcript && commands.includes(candidate) ? candidate : '' }
}

export function manualSignal(ai, agent, method, event, signal) {
  const requestId = crypto.randomUUID()
  return new Promise((resolve, reject) => {
    const finish = (error, value) => {
      clearTimeout(timer)
      ai.off(event, onResult)
      signal.removeEventListener('abort', abort)
      if (error) reject(error)
      else resolve(value)
    }
    const abort = () => finish(signal.reason)
    const onResult = (sender, { payload }) => {
      if (sender !== agent || payload.requestId !== requestId) return
      if (payload.success) finish(null, payload.turnId)
      else finish(new Error('声网拒绝本轮语音，请重新按住说话。'))
    }
    const timer = setTimeout(() => finish(new Error('声网没有确认本轮语音。')), 6000)
    ai.on(event, onResult)
    signal.addEventListener('abort', abort, { once: true })
    if (signal.aborted) return abort()
    ai[method](agent, requestId).catch(() => finish(new Error('声网信令发送失败。')))
  })
}
