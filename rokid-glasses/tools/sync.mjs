// Keep the native bundle self-contained, with the exact same adventure as the browser.
import { mkdirSync, copyFileSync } from 'node:fs'
const root = new URL('../', import.meta.url)
for (const dir of ['app/shared/', 'dist/']) mkdirSync(new URL(dir, root), {recursive:true})
for (const name of ['game.js', 'intent.js']) {
  copyFileSync(new URL('../rokid-preview/src/' + name, root), new URL('app/shared/' + name, root))
}
