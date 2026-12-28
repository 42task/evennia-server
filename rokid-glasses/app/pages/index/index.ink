<script def>
{
  "navigationBarTitleText":"风暴海岸",
  "target":"_blank",
  "description":"在风暴海岸寻找古堡神剑。滑动选项，轻点行动，长按说话，双击打开菜单。",
  "schema":{"data":{"type":"object","properties":{},"additionalProperties":false}}
}
</script>
<script setup>
import { createGame } from '../../gamepad.js'
import { createKeys } from '../../keys.js'
import { draw } from '../../display.js'

export default {
  onLoad() {
    this.ready = false
    this.visible = false
    this.c = null
    this.game = createGame({paint: frame => {
      if (!this.c) return
      draw(this.c, frame)
      this.c.flush()
    }})
    this.keys = createKeys(this.game)
  },
  onReady() { this.ready = true; if (this.visible) this.openScreen() },
  // A voice-only host can send keys without ever mounting a canvas.
  onShow() { this.visible = true; this.openScreen() },
  openScreen() {
    if (this.ready && !this.c && globalThis.navigator?.renderingEnabled!==false) {
      try {
        if (typeof wx!=='undefined') this.c = wx.createCanvasContext('screen')
      } catch { this.c = null }
    }
    this.game.show()
    console.log(this.c ? '[storm-coast] 1.3.6 HUD ready' : '[storm-coast] 1.3.6 voice ready')
  },
  onHide() {
    this.visible = false
    this.c = null
    this.keys.reset()
    this.game.hide()
  },
  onUnload() {
    this.visible = false
    this.c = null
    this.keys.reset()
    this.game.dispose()
  },
  onKeyDown(e) { if (this.visible) this.keys.key(e,false) },
  onKeyUp(e) { if (this.visible) this.keys.key(e,true) }
}
</script>
<page>
  <canvas id="screen" width="480" height="320" style="width:480px;height:320px;"></canvas>
</page>
