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
    this.game = createGame({paint: frame => {
      if (!this.c) return
      draw(this.c, frame)
      this.c.flush()
    }})
    this.keys = createKeys(this.game)
  },
  onReady() { this.ready = true; if (this.visible) this.openScreen() },
  onShow() { this.visible = true; if (this.ready) this.openScreen() },
  openScreen() {
    this.c = wx.createCanvasContext('screen')
    this.game.show()
    console.log('[storm-coast] ready')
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
  onKeyDown(e) { if (this.c) this.keys.key(e,false) },
  onKeyUp(e) { if (this.c) this.keys.key(e,true) }
}
</script>
<page>
  <canvas id="screen" width="480" height="320" style="width:480px;height:320px;"></canvas>
</page>
