import test from 'node:test';
import assert from 'node:assert/strict';
import { createSpeech } from '../app/voice.js';

function fixture(t, {onSpeaking}={}) {
  const states = [], sent = [], errors = [], sessions = [], players = [], tasks = [];
  const errorKinds = [];
  const speech = createSpeech({
    onSpeaking,
    onState: (...state) => states.push(state),
    onTranscript: words => sent.push(words),
    onError(error, kind) { errors.push(error); errorKinds.push(kind); },
  });
  const runtime = {
    SpeechRecognition: class {
      constructor() { sessions.push(this); }
      start() {}
      stop() { this.stops = (this.stops || 0) + 1; }
      abort() {
        this.aborted = true;
        this.onerror({ error: 'aborted' });
        this.onend();
      }
      results(...parts) {
        this.onresult({ results: parts.map(([transcript, isFinal]) => ({ 0: { transcript }, isFinal })) });
      }
    },
    SpeechSynthesisUtterance: class {
      constructor(text) { this.text = text; }
    },
    speechSynthesis: {
      async synthesize({ text }, options) {
        const task = {
          text, options, state: 'running',
          abort() { this.state = 'aborted'; this.onabort?.(); },
        };
        tasks.push(task);
        return task;
      },
    },
    SpeechAudioPlayer: class {
      constructor(task) {
        this.task = task;
        this.audioPlayer = {
          onEnded: handler => { this.ended = handler; },
          onError: handler => { this.error = handler; },
        };
        players.push(this);
      }
      play() { this.playing = true; }
      stop() { this.playing = false; }
      destroy() { this.destroyed = true; }
    },
  };
  for (const [key, value] of Object.entries(runtime)) {
    const previous = Object.getOwnPropertyDescriptor(globalThis, key);
    globalThis[key] = value;
    t.after(() => {
      if (previous) Object.defineProperty(globalThis, key, previous);
      else delete globalThis[key];
    });
  }
  t.after(() => speech.dispose());
  return { speech, states, sent, errors, errorKinds, sessions, players, tasks };
}

test('hold, revise hypotheses, release, commit a single cumulative final at end', t => {
  const { speech, sessions, states, sent, errors } = fixture(t);
  assert.equal(speech.start(), true);
  assert.equal(speech.start(), false);
  const [asr] = sessions;
  assert.equal(asr.lang, 'zh-CN');
  assert.equal(asr.continuous, false);
  assert.equal(asr.interimResults, true);
  asr.results(['向备', false]);
  assert.deepEqual(states.at(-1), ['listen', '向备']);
  speech.stop();
  speech.stop();
  assert.equal(asr.stops, 1);
  assert.deepEqual(states.at(-1), ['wait', '向备']);
  asr.results(['向北', true], ['奏', false]);
  asr.results(['向北', true], ['走', true]);
  assert.deepEqual(sent, []);
  asr.onend();
  asr.onend();
  asr.onerror({ error: 'network' });
  speech.stop();
  assert.deepEqual(states.at(-1), ['idle', '']);
  assert.deepEqual(sent, ['向北走']);
  assert.deepEqual(errors, []);
});

test('auto-end during a pause holds the command until release', t => {
  const { speech, sessions, sent } = fixture(t);
  speech.start();
  sessions[0].results([' 搜索残骸 ', true]);
  sessions[0].onend();
  assert.deepEqual(sent, []);
  speech.stop();
  assert.equal(sessions[0].stops, undefined);
  assert.deepEqual(sent, ['搜索残骸']);
});

test('interim only, permission denied and missing recognizer never submit a command', t => {
  const { speech, sessions, states, sent, errors } = fixture(t);
  speech.start();
  sessions[0].results(['攻击', false]);
  speech.stop();
  sessions[0].onend();
  speech.start();
  sessions[1].onerror({ error: 'not-allowed' });
  sessions[1].onend();
  assert.deepEqual(states.at(-1), ['idle', '']);
  SpeechRecognition.prototype.start = () => { throw new DOMException('', 'NotAllowedError'); };
  assert.equal(speech.start(), false);
  delete globalThis.SpeechRecognition;
  assert.equal(speech.start(), false);
  assert.deepEqual(sent, []);
  assert.equal(errors.length, 4);
  assert.match(errors[0], /没听清/);
  assert.match(errors[1], /允许麦克风/);
  assert.match(errors[2], /允许麦克风/);
  assert.match(errors[3], /不支持/);
});

test('cancel, focus loss and dispose discard pending callbacks, including abort events', t => {
  const { speech, sessions, sent, errors } = fixture(t);
  speech.start();
  speech.stop();
  speech.cancel();
  speech.start();
  sessions[0].results(['过期指令', true]);
  sessions[0].onend();
  speech.dispose();
  sessions[1].results(['过期指令', true]);
  sessions[1].onend();
  speech.stop();
  assert.ok(sessions.every(asr => asr.aborted));
  assert.equal(speech.start(), false);
  assert.deepEqual(sent, []);
  assert.deepEqual(errors, []);
});

test('lost release and missing final event bound microphone and waiting time', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const { speech, sessions, errors, states } = fixture(t);
  speech.start();
  t.mock.timers.tick(20000);
  speech.start();
  speech.stop();
  t.mock.timers.tick(6000);
  assert.ok(sessions.every(asr => asr.aborted));
  assert.deepEqual(states.at(-1), ['idle', '']);
  assert.equal(errors.length, 2);
});

test('press interrupts playback and cancels synthesis even if creation is pending', async t => {
  const { speech, players, tasks, errors } = fixture(t);
  await speech.read('观察海岸');
  assert.equal(players[0].playing, true);
  assert.equal(tasks[0].text, '观察海岸');
  speech.start();
  assert.equal(players[0].playing, false);
  assert.equal(players[0].destroyed, true);
  assert.equal(tasks[0].state, 'aborted');
  await speech.read('录音时忽略');
  speech.cancel();
  const pending = speech.read('尚未开始');
  speech.start();
  await pending;
  assert.equal(tasks[1].options.signal.aborted, true);
  assert.equal(tasks[1].state, 'aborted');
  assert.equal(players.length, 1);
  assert.deepEqual(errors, []);
});

test('newest reading wins and completed audio is released only at playback end', async t => {
  const { speech, tasks, players, errors } = fixture(t);
  const first = speech.read('旧情报');
  const second = speech.read('新情报');
  await Promise.all([first, second]);
  assert.equal(players.length, 1);
  assert.equal(players[0].task.text, '新情报');
  tasks[1].state = 'completed';
  assert.equal(players[0].playing, true);
  players[0].ended();
  assert.equal(players[0].destroyed, true);
  players[0].error();
  assert.deepEqual(errors, []);
});

test('music ducking ends on failure, interruption or actual playback end',async t=>{
  const levels=[]
  const {speech,players}=fixture(t,{onSpeaking:value=>levels.push(value)})
  await speech.read('海岸')
  assert.deepEqual(levels,[true])
  players[0].error()
  await speech.read('客栈')
  speech.start()
  speech.cancel()
  await speech.read('老树')
  players[1].ended()
  assert.deepEqual(levels,[true,false,true,false,true])
  players[2].ended()
  assert.deepEqual(levels,[true,false,true,false,true,false])
})

test('queued options start on playback end, retain order and keep music quiet throughout', async t => {
  const levels = [];
  const { speech, tasks, players } = fixture(t, { onSpeaking: value => levels.push(value) });
  const first = speech.enqueue('当地操作');
  speech.enqueue('通用操作');
  speech.enqueue('本机操作');
  await first;
  assert.equal(tasks.length, 1);
  players[0].ended();
  await Promise.resolve();
  players[0].ended();
  assert.equal(tasks.length, 2);
  players[1].ended();
  await Promise.resolve();
  assert.deepEqual(tasks.map(task => task.text), ['当地操作', '通用操作', '本机操作']);
  assert.deepEqual(levels, [true]);
  players[2].ended();
  assert.deepEqual(levels, [true, false]);
  assert.ok(players.every(player => player.destroyed));
});

test('focus changes, microphone capture, silence and disposal discard buffered options', async t => {
  const { speech, tasks, players, errors } = fixture(t);
  await speech.read('当前菜单');
  speech.enqueue('失效选项');
  await speech.read('第二项');
  players[0].ended();
  speech.enqueue('第三项');
  speech.start();
  speech.enqueue('收音中');
  speech.cancel();
  players[1].ended();
  await speech.enqueue('手记');
  speech.enqueue('第二页');
  speech.silence();
  players[2].ended();
  await speech.enqueue('房间');
  speech.enqueue('同房旅人');
  speech.dispose();
  players[3].ended();
  speech.enqueue('已退出');
  assert.deepEqual(tasks.map(task => task.text), ['当前菜单', '第二项', '手记', '房间']);
  assert.deepEqual(errors, []);
});

test('unavailable TTS and playback failure leave text commands usable', async t => {
  const { speech, players, errors, errorKinds } = fixture(t);
  await speech.read('风暴逼近');
  speech.enqueue('旧选项');
  players[0].error();
  players[0].ended();
  assert.equal(players[0].destroyed, true);
  delete globalThis.SpeechAudioPlayer;
  await speech.read('显示文字');
  assert.equal(errors.length, 2);
  assert.deepEqual(errorKinds, ['tts', 'tts']);
  assert.equal(speech.start(), true);
});
