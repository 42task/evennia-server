import test from 'node:test';
import assert from 'node:assert/strict';
import { skyline } from '../app/skyline.js';

function render(art, left, top) {
  const pixels = new Uint8Array(186 * 40);
  let calls = 0;
  skyline({
    fillRect(x, y, w, h) {
      calls++;
      assert.match(this.fillStyle, /^#00[0-9a-f]{2}00$/i);
      assert.ok([x, y, w, h].every(Number.isInteger));
      x -= left;
      y -= top;
      assert.ok(x >= 0 && w > 0 && x + w <= 186);
      assert.ok(y >= 0 && h > 0 && y + h <= 40);
      if (calls === 1) {
        assert.equal(this.fillStyle, '#000000');
        assert.deepEqual([x, y, w, h], [0, 0, 186, 40]);
      }
      const green = parseInt(this.fillStyle.slice(3, 5), 16);
      for (let i = y; i < y + h; i++) {
        const start = i * 186 + x;
        pixels.fill(green, start, start + w);
      }
    }
  }, art, left, top);
  assert.ok(calls < 350, `${art} needs ${calls} rectangles`);
  assert.equal(new Set(pixels).size, 5);
  return pixels;
}

test('all four scenes render within the HUD, including after moving a cached scene', () => {
  const seen = new Set();
  for (const art of ['cliff', 'inn', 'castle', 'tomb']) {
    const pixels = render(art, 294, 6);
    assert.deepEqual(render(art, 0, 0), pixels);
    seen.add(pixels.join(','));
  }
  assert.equal(seen.size, 4);
});
