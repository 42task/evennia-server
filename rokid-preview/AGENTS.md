# Prototype Instructions

Run the local server yourself and open the preview in the browser available to this environment. Do not give the user server-start instructions when you can run it.

Before making substantial visual changes, use the Product Design plugin's `get-context` skill when the visual source is unclear or no longer matches the current goal. When the user gives durable prototype-specific design feedback, preferences, or decisions, record them in `AGENTS.md`.

When implementing from a selected generated mock, treat that image as the source of truth for layout, component anatomy, density, spacing, color, typography, visible content, and hierarchy.

Build app UI in `src/`. Keep `.openai/hosting.json`, `worker/index.js`, `scripts/prepare-sites-build.mjs`, and `tests/sites-worker.test.mjs` intact so the same local prototype can be handed to Sites. Before a Sites handoff, run `npm run build` and `npm run test:sites`; the build must leave `dist/client/index.html`, `dist/server/index.js`, and `dist/.openai/hosting.json`.

## 风暴海岸

已绑定微信小程序的玩家进入就能玩，自动继续当前冒险。眼镜界面常显玩家信息，优先按住镜腿说话、松开发送，再阅读游戏反馈。保留无麦克风操作。浏览器原型清晰区分本地模拟与实际服务。

浏览器模拟版支持玩家与 AI 合写小说。玩家的实际选择和结果决定每章情节，抵达关键地点自动成章，在冒险手记里阅读，写作期间可以继续玩。

小说可生成竖屏条漫。条漫要有清晰可读的中文文字，导出的图片也要保留文字。分镜依据玩家真实经历，保留玩家修改过的正文。
