// Do not silently fall back to a cloud voice.
export function localVoice(voices) {
  return voices.filter(v=>v.localService && /^(zh|cmn)(-|_|$)/i.test(v.lang))
    .sort((a,b)=>Number(/CN|Hans/i.test(b.lang))-Number(/CN|Hans/i.test(a.lang)))[0]
}

export function narrator({synth,Utterance,createAudio,mac,onUnavailable}) {
  let current=null
  function stop() {
    const last=current
    current=null
    if (last?.file) last.file.pause()
    if (last?.utterance) synth.cancel()
  }
  function read(s,screen) {
    stop()
    const turn={}
    current=turn
    function done() {
      if (current===turn) current=null
    }
    function failed() {
      if (current!==turn) return
      done()
      onUnavailable()
    }
    function fallback() {
      if (current!==turn) return
      if (!mac) return failed()
      const id=[s.scene,s.seal,+s.sword,+s.clue,+s.told].join('.')
      const file=turn.file=createAudio('/__local/narrate/'+id)
      file.onended=done
      file.onerror=failed
      file.play().catch(failed)
    }
    const voice=localVoice(synth?.getVoices?.()||[])
    if (!voice || !Utterance) return fallback()
    try {
      const u=turn.utterance=new Utterance(screen.place+'。'+screen.lines.join(''))
      u.lang=voice.lang
      u.voice=voice
      u.rate=1
      u.onend=done
      u.onerror=fallback
      synth.speak(u)
    } catch {fallback()}
  }
  return {stop,read}
}
