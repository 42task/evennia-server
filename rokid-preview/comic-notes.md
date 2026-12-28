# 《风暴海岸》条漫美术记录

条漫以 [《桥板翻起时，风声灌满耳孔》](sample-chapter.md) 的 13 步测试旅程为底稿。开场向前冲的「咔嚓」和重返吊桥时的「咔哒」互相照应。橙色兜帽、提灯和剑鞘皮带贯穿全篇。

## 画面制作

客栈内掌柜、茶杯、剑鞘三格用 Codex 内置 ImageGen 绘制。使用项目自己的 [旅人](public/art/traveler.webp)、[海崖](public/art/coast.png)、[客栈](public/art/inn.webp) 作造型与配色参考。[客栈原画](public/comic/innkeeper.webp) 不带文字，以便按每局故事重新排版。这三格的最终提示词如下。

```text
Draw an original, beautifully finished cinematic fantasy Chinese vertical color graphic novel, PRINT-QUALITY full-bleed, in a tall portrait 2:3 sheet, intended to be read on a phone. This page must have exactly THREE independent HORIZONTAL PANELS STACKED from top to bottom, equal height, each panel 2:1 wide panorama, spanning the entire width. Perfectly straight horizontal cuts at one third and two thirds with a very thin pure black seam. No outer margins. The panels do not overlap. No lettering or writing whatsoever, no title, no speech balloons, no subtitles, no text boxes, no signs or symbols, no watermarks. I will typeset Chinese later. Prioritize a dramatic visual story.
Reference 1 supplies the traveler design. Reference 2 supplies the world and costume colors, Reference 3 the inn and innkeeper. Translate the pixel references into stunning mature hand-inked graphic novel art. NOT pixels. Big assured black ink silhouettes, varied dry brush linework and fine graphic hatching, watercolor/gouache wash on subtly grainy print surface, graphic novel spot-color printing, very legible shapes on mobile. Strong cobalt blue moonlight, rich indigo and black, turquoise sea spray like scrolling brush lines, and an iconic vivid burnt vermilion-orange cloak and amber light. Elegant dynamic silhouettes and emotionally lucid camera angles. Consistent hero in every panel: ONE short mysterious adult wayfarer with a bright ORANGE pointed fabric hood and wind-whipped tattered orange scarf and mantle, dark navy tunic, brown gauntlets and boots, a completely black face in hood shadow with only two glowing tiny warm golden eye dots, no other facial features, a square brass lantern with yellow flame on the belt. No skin on hero. Set at night in a coastal gale. No modernity. Do not show anything from the other panels inside a panel. Each panel is a single shot, with a distinct composition.
Sheet C. Amber firelit inn at night, rich rusty gold, indigo shadows. Warm intimate scenes with highly legible gesture.
TOP 1/3: Big close shot over the wet orange hood of our traveler on far left to the rugged middle-aged thick brown-bearded innkeeper, friendly but serious eyes, rolled cream linen sleeves and dark leather apron, behind the inn bar at right, leaning in and telling the traveler a secret. Keep his head in right half; shadowed tavern background on upper left to allow adding speech balloon later. Rain-blue window with night castle far behind.
MIDDLE 1/3: Tender tight frontal portrait of the orange-hooded traveler, two glowing yellow dots in a pool of black shadow, cradling a small steaming stoneware cup of tea with two brown gloved hands, glowing amber light and curling white steam reaching the orange hood, water dripping from cloth. Simple silhouette.
BOTTOM 1/3: Macro detail: at the fireplace the traveler's single brown gauntleted hand and bright orange cloak sleeve pull a plain iron sword still INSIDE its dark brown leather scabbard from a wooden barrel. Make the long, thick brown leather belt with a substantial square brass buckle hanging loosely from its sheath center stage, picked out in gold firelight. Hilt and simple cruciform guard above, no exposed blade. Focus on belt and buckle.
```

其余画面由 Codex 编写的矢量程序绘制。蓝色海崖、跌落、二次过桥和东岸的画面在 [coastArt.js](src/coastArt.js)，桥板、铁链和皮带特写在 [detailArt.js](src/detailArt.js)，树林与河岸客栈在 [innArt.js](src/innArt.js)，古堡和结局在 [cryptArt.js](src/cryptArt.js)。

## 阅读与排字

[ComicReader.jsx](src/ComicReader.jsx) 中的 firstIssue 是首章的完整改编分镜，玩家各局的分镜由 [comicPlan.js](src/comicPlan.js) 按本章已发生的事件和正文匹配。[drawComic.js](src/drawComic.js) 把标题、气泡、拟声字与旁白排入画面。玩家正文留在浏览器内，绘制和保存长图无需向模型提交内容。

[阅读第一章](http://127.0.0.1:4173/?comic=1) · [查看长图](storm-coast-01.jpg)
