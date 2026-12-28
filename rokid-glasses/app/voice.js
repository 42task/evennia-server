// Rokid AIUI. Each press owns one microphone session and each reading owns
// its own player. Late callbacks cannot submit a turn or restart old audio.
const NO_MATCH = '没听清，请再说一次';

function recognitionError(error) {
  switch (error?.error || error?.name) {
    case 'not-allowed':
    case 'NotAllowedError':
    case 'SecurityError': return '请在系统设置中允许麦克风';
    case 'audio-capture': return '麦克风不可用';
    case 'network': return '语音识别连接失败';
    case 'no-speech': return NO_MATCH;
    default: return '语音识别失败，请重试';
  }
}

function release(action) {
  try { action(); } catch { /* The platform may already have closed it. */ }
}

export function createSpeech({ onState, onTranscript, onError, onSpeaking }) {
  let turn = null;
  let reading = null;
  let disposed = false;

  function finish(session, error, submit = false) {
    if (turn !== session) return;
    turn = null;
    if (session.timer != null) clearTimeout(session.timer);
    if (!session.ended) release(() => session.recognition?.abort());
    if (disposed) return;
    onState('idle', '');
    if (error) onError(error);
    else if (submit) onTranscript(session.final);
  }

  function start() {
    if (disposed || turn) return false;
    silence();
    if (typeof SpeechRecognition !== 'function') {
      onError('当前系统不支持语音识别');
      return false;
    }
    const session = { released: false, ended: false, final: '', words: '' };
    turn = session;
    const fail = error => finish(session, recognitionError(error));
    try {
      const recognition = new SpeechRecognition();
      session.recognition = recognition;
      recognition.lang = 'zh-CN';
      recognition.continuous = false;
      recognition.interimResults = true;
      recognition.onerror = fail;
      recognition.onnomatch = () => finish(session, NO_MATCH);
      recognition.onresult = event => {
        if (turn !== session || session.ended) return;
        // AIUI results are cumulative. Rebuild them to replace hypotheses.
        let words = '';
        let final = '';
        for (let i = 0; i < event.results.length; i++) {
          const result = event.results[i];
          const text = result[0]?.transcript || '';
          words += text;
          if (result.isFinal) final += text;
        }
        session.words = words.trim();
        session.final = final.trim();
        onState(session.released ? 'wait' : 'listen', session.words);
      };
      recognition.onend = () => {
        if (turn !== session) return;
        session.ended = true;
        if (!session.final) finish(session, NO_MATCH);
        else if (session.released) finish(session, null, true);
      };
      // An unmatched key-down must never leave the microphone on.
      session.timer = setTimeout(() => finish(session, '录音超时，请重试'), 20000);
      onState('listen', '');
      recognition.start()?.catch?.(fail);
    } catch (error) { fail(error); }
    return turn === session;
  }

  function stop() {
    const session = turn;
    if (!session || session.released) return;
    session.released = true;
    // Single-shot ASR may already have ended during a pause in speech.
    if (session.ended) return finish(session, null, true);
    if (session.timer != null) clearTimeout(session.timer);
    session.timer = setTimeout(() => finish(session, '识别超时，请重试'), 6000);
    onState('wait', session.words);
    const fail = error => finish(session, recognitionError(error));
    try { session.recognition.stop()?.catch?.(fail); }
    catch (error) { fail(error); }
  }

  function cancel() {
    if (turn) finish(turn);
  }

  function silence() {
    if (!reading) return;
    releasePlayer(reading);
    release(() => onSpeaking?.(false));
  }

  function releasePlayer(active) {
    reading = null;
    if (active.timer != null) clearTimeout(active.timer);
    release(() => active.player?.stop());
    release(() => active.player?.destroy());
    release(() => active.controller?.abort());
    if (active.task?.state === 'running') release(() => active.task.abort());
  }

  function enqueue(text) {
    if (!reading) return read(text);
    if (text?.trim()) reading.queue.push(text);
  }

  async function read(text) {
    if (disposed || turn || !text?.trim()) return;
    silence();
    return play(text);
  }

  // Only natural playback completion hands the remaining list to a new player.
  // A swipe, microphone request or failure discards the entire old list.
  async function play(text, queue) {
    // The shared speak() queue cannot be interrupted on AIUI.
    if (typeof speechSynthesis === 'undefined' || !speechSynthesis?.synthesize
        || typeof SpeechSynthesisUtterance !== 'function' || typeof SpeechAudioPlayer !== 'function') {
      if (queue) release(() => onSpeaking?.(false));
      onError('当前系统不支持朗读', 'tts');
      return;
    }
    const active = { queue: queue || [] };
    reading = active;
    if (!queue) release(() => onSpeaking?.(true));
    const fail = () => {
      if (reading !== active) return;
      silence();
      onError('朗读失败，请重试', 'tts');
    };
    try {
      const options = { subtitles: 'none' };
      if (typeof AbortController === 'function') {
        active.controller = new AbortController();
        options.signal = active.controller.signal;
      }
      active.timer = setTimeout(fail, 45000);
      const task = await speechSynthesis.synthesize(new SpeechSynthesisUtterance(text.trim()), options);
      task.finished?.catch(fail);
      if (reading !== active) {
        if (task.state === 'running') release(() => task.abort());
        return;
      }
      active.task = task;
      if (task.state === 'errored' || task.state === 'aborted') return fail();
      task.onerror = task.onabort = fail;
      const player = new SpeechAudioPlayer(task);
      active.player = player;
      // Generation can finish while audio is still buffered for playback.
      player.audioPlayer.onEnded(() => {
        if (reading !== active) return;
        if (!active.queue.length) return silence();
        releasePlayer(active);
        void play(active.queue.shift(), active.queue);
      });
      player.audioPlayer.onError(fail);
      player.play()?.catch?.(fail);
    } catch { fail(); }
  }

  function dispose() {
    disposed = true;
    cancel();
    silence();
  }

  return { start, stop, cancel, read, enqueue, silence, dispose };
}
