// Some glasses report raw contact (GlobalHook), then a separate gesture.
// Only the recognized Enter/Tap can confirm a short touch. A swipe or Back
// always cancels the raw contact before it can commit an action.
export function createKeys(game, now = Date.now) {
  let hold, ignoreTapUntil = 0, canceledKey
  function drop() {
    if (hold?.timer != null) clearTimeout(hold.timer)
    hold = null
  }
  function key(e, up) {
    const code = e.code
    const back = ['Backspace','Escape','DoubleTap'].includes(code)
    const delta = ['ArrowUp','ArrowLeft'].includes(code) ? -1 : ['ArrowDown','ArrowRight'].includes(code) ? 1 : 0
    const raw = code === 'GlobalHook'
    if (!raw && !back && !delta && code !== 'Enter' && code !== 'Tap') return
    if (back && game.canExit()) return
    e.preventDefault?.()
    e.stopPropagation?.()
    if (e.repeat) return
    if (back || delta) {
      if (!up) canceledKey = null
      if (hold?.long) {
        canceledKey = code
        ignoreTapUntil = now() + 440
        game.cancelTalk()
      }
      drop()
      if (up) {
        if (canceledKey === code) { canceledKey = null; return }
        if (back) game.back()
        else game.move(delta)
      }
      return
    }
    if (!up) {
      if (hold) { hold[code] = true; return }
      if (!raw && now() < ignoreTapUntil) return
      const current = hold = { [code]: true }
      if (game.canTalk()) {
        current.timer = setTimeout(() => {
          if (hold !== current || !game.canTalk()) return
          current.long = true
          game.beginTalk(false)
        }, 390)
      }
      return
    }
    if (hold && !hold[code]) return
    const long = hold?.long
    drop()
    if (long) {
      ignoreTapUntil = now() + 440
      game.endTalk()
    } else if (!raw && now() >= ignoreTapUntil) {
      game.press()
    }
  }
  return { key, reset() { drop(); ignoreTapUntil = 0; canceledKey = null } }
}
