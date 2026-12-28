import {useEffect, useRef, useState} from 'react'
import {createVoiceSession} from '@voice'
import {createSpeech,idle} from './speech'

export function useSpeech(onSend, onError, commands) {
  const [speech, setSpeech] = useState(idle)
  const callbacks = useRef()
  callbacks.current = {onSend, onError}
  const [engine] = useState(()=>createSpeech({
    Speech:window.SpeechRecognition || window.webkitSpeechRecognition,
    createVoiceSession,
    setSpeech,
    onSend:(...args)=>callbacks.current.onSend(...args),
    onError:(...args)=>callbacks.current.onError(...args)
  }))
  useEffect(()=>{
    const hidden = () => {if (document.hidden) engine.cancel()}
    window.addEventListener('blur',engine.cancel)
    document.addEventListener('visibilitychange',hidden)
    return () => {
      engine.cancel()
      window.removeEventListener('blur',engine.cancel)
      document.removeEventListener('visibilitychange',hidden)
    }
  },[engine])
  return {...engine,speech,start:()=>engine.start(commands)}
}
