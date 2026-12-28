// One native decoder per channel. Neither the Ogg data nor the decoded
// samples need to live in the JS heap.
export function createSoundPlayer() {
  const channels={music:null,fx:null}
  let selected,paused=false,reading=false
  const current=item=>channels[item.slot]===item

  function release(item) {
    if (!item || !current(item)) return
    // stop/destroy can themselves trigger onEnded or onError.
    channels[item.slot]=null
    try { item.player.stop()?.catch?.(()=>{}) } catch {}
    try { item.player.destroy()?.catch?.(()=>{}) } catch {}
  }
  function level(item) {
    if (!item || !current(item)) return
    try {
      item.player.volume=item.slot==='music' ? (reading ? .06 : .24) : (reading ? .16 : .42)
    } catch { release(item) }
  }
  async function hold(item) {
    item.playing=false
    const attempt=++item.attempt
    try { await item.player.pause() }
    catch { if (attempt===item.attempt) release(item) }
  }
  async function play(item) {
    if (!current(item) || !item.ready || item.playing || paused) return
    item.playing=true
    const attempt=++item.attempt
    try {
      const started=item.player.play()
      if (!started?.then) return
      await started
      // A play request may complete after the mic has taken priority.
      if (current(item) && paused) void hold(item)
    } catch {
      // A rejected, pre-pause play must not cancel a newer resume.
      if (attempt===item.attempt) release(item)
    }
  }
  function open(slot,name,loop=false) {
    if (paused || !name || typeof AudioPlayer!=='function') return
    const item=channels[slot]={slot,ready:false,playing:false,attempt:0}
    const finish=()=>release(item)
    try {
      const player=item.player=new AudioPlayer()
      player.autoplay=false
      player.loop=loop
      player.onError(finish)
      if (!loop) player.onEnded(finish)
      const ready=()=>{
        if (!current(item)) return
        item.ready=true
        // Preparing a new source can reset the native volume on Ink 0.21.
        level(item)
        void play(item)
      }
      player.onCanplay?.(ready)
      player.src='/assets/sound/'+name+'.ogg'
      if (player.onCanplay) level(item)
      else ready()
    } catch { finish() }
  }
  function startSelected() {
    if (paused || !selected?.pending) return
    // Keep a finished ending selected until the scene actually changes.
    selected.pending=false
    open('music',selected.name,selected.loop)
  }
  function track(name,loop=true) {
    if (name===selected?.name) return
    selected=name ? {name,loop,pending:true} : null
    release(channels.music)
    startSelected()
  }
  function effect(name) {
    release(channels.fx)
    open('fx',name)
  }
  function pause(value) {
    if (paused===value) return
    paused=value
    const music=channels.music
    if (paused) {
      release(channels.fx)
      if (music?.playing) void hold(music)
    } else if (music) void play(music)
    else startSelected()
  }
  function speaking(value) {
    if (reading===value) return
    reading=value
    level(channels.music)
    level(channels.fx)
  }
  function close() {
    selected=null
    paused=reading=false
    release(channels.music)
    release(channels.fx)
  }
  return {track,effect,pause,speaking,close}
}
