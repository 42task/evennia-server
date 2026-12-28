import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { narratorPlugin } from "./scripts/narrator.mjs";
import { resolve } from 'node:path'

export default defineConfig(async ({command}) => {
  const dev = command === 'serve'
  const {ROKID_VOICE,AGORA_APP_ID,AGORA_APP_CERTIFICATE,MINIMAX_API_KEY} = process.env
  const cloud = dev && ROKID_VOICE === '1' && Boolean(MINIMAX_API_KEY?.trim()) &&
    [AGORA_APP_ID,AGORA_APP_CERTIFICATE].every(s=>/^[a-f0-9]{32}$/i.test(s))
  if (dev && ROKID_VOICE === '1' && !cloud) console.warn('缺少声网或 MiniMax 配置，使用浏览器语音识别。')
  const plugins = [react(), narratorPlugin()]
  if (dev) {
    const {novelistPlugin} = await import(resolve('scripts/novelist.mjs'))
    plugins.push(novelistPlugin())
  }
  if (cloud) {
    const {voicePlugin}=await import(resolve('voice/server.mjs'))
    plugins.push(voicePlugin())
  }
  return {
    build: {outDir: "dist/client"},
    define: {
      __MAC_NARRATION__:JSON.stringify(dev && process.platform==='darwin'),
      __CLOUD__:JSON.stringify(cloud),
    },
    resolve: {alias:{'@voice':resolve(cloud?'voice/client.js':'src/no-cloud.js')}},
    optimizeDeps: {include: ["react", "react-dom/client"]},
    server: {
      host: "127.0.0.1",
      allowedHosts: ["terminal.local"],
      warmup: {clientFiles: ["./src/main.jsx"]},
    },
    plugins
  }
})
