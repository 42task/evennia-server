import assert from "node:assert/strict";
import test from "node:test";
import { endings, initial, input, tombs, valid, view, weapon } from "../src/game.js";
import { resolve } from "../src/intent.js";

function follow(state, ...destinations) {
  for (const to of destinations) {
    const pick = view(state).actions.findIndex(action => action.to === to);
    assert.notEqual(pick, -1, `No route from ${state.scene} to ${to}`);
    state = input({ ...state, pick }, "ok");
    assert.ok(valid(state));
  }
  return state;
}

const crossing = ["bridge", "wind", "crossed", "gate"];
const armed = ["tree", "outside", "inn", "talk", "blade", "outside", "cliff"];
const treasure = ["carving", "hall", "tomb", "spirit"];

test("all 26 scenes are reachable and every displayed choice works by touch and voice", () => {
  const queue = [initial([], 0)];
  const seen = new Set();
  const scenes = new Set();
  for (const state of queue) {
    // Ignore the history and step counter to avoid traversing unlimited loops.
    const { steps, log, endings, ...flags } = state;
    const key = JSON.stringify(flags);
    if (seen.has(key)) continue;
    seen.add(key);
    scenes.add(state.scene);
    const { actions, lines, place } = view(state);
    assert.equal(lines.length, 2);
    assert.ok(lines.every(line => line.length > 0 && line.length <= 20), place);
    assert.ok(actions.length >= 1 && actions.length <= 6, place);
    let current = input(state, "prev");
    assert.equal(current.pick, actions.length - 1);
    for (const [index, action] of actions.entries()) {
      current = input(current, "next");
      assert.equal(current.pick, index);
      for (const label of [action.title, action.command, "我想"+action.title]) {
        assert.equal(resolve(label, actions), index, `${place} / ${label}`);
      }
      const next = input(current, "ok");
      assert.ok(valid(next), `${place} / ${action.title}`);
      assert.equal(next.pick, 0);
      if (action.to === "new") continue;
      assert.equal(next.steps, steps + 1);
      assert.equal(next.scene, next.hp === 0 ? "lost" : action.to);
      assert.deepEqual(next.log.at(-1), { from: place, cmd: action.command, to: view(next).place });
      queue.push(next);
    }
  }
  assert.deepEqual(scenes, new Set([
    "cliff", "sign", "tree", "outside", "inn", "talk", "blade", "tea",
    "bridge", "wind", "ledge", "crossed", "gate", "echo", "carving", "hall",
    "cell", "tomb", "spirit", "battle", "wound", "parry", "lost", "freed", "victor", "escape",
  ]));
});

test("each carving identifies exactly one of five doors, with a retry after a wrong turn", () => {
  assert.equal(tombs.length, 5);
  for (const [seal, [, inscription]] of tombs.entries()) {
    const gate = follow(initial([], (seal + 0.5) / 5), ...crossing);
    assert.equal(gate.seal, seal);
    const unread = follow(gate, "hall");
    assert.equal(input({ ...unread, pick: seal }, "ok").scene, "cell");
    const stone = follow(gate, "carving");
    assert.equal(view(stone).lines[1], inscription);
    const hall = follow(stone, "hall");
    for (const [pick, [label]] of tombs.entries()) {
      assert.equal(view(hall).actions[pick].title, label);
      const next = input({ ...hall, pick }, "ok");
      assert.equal(next.scene, pick === seal ? "tomb" : "cell");
      assert.equal(next.hp, pick === seal ? 3 : 2);
      if (pick !== seal) assert.equal(follow(next, "hall", "tomb").hp, 2);
    }
  }
});

test("all three endings persist across replays without duplicates", () => {
  const first = follow(initial(), ...crossing, ...treasure);
  assert.equal(weapon(first), "雷鸣阔剑");
  assert.ok(!view(first).actions.some(a => a.to === "freed"));
  const escaped = follow(first, "escape");
  const equipped = follow(escaped, "new", ...armed);
  assert.equal(weapon(equipped), "铁剑");
  const saved = follow(equipped, "bridge", "crossed", "gate", ...treasure, "freed");
  const won = follow(saved, "new", ...crossing, ...treasure, "battle", "parry", "victor");
  assert.deepEqual(won.endings, ["escape", "freed", "victor"]);
  assert.equal(won.endings.length, Object.keys(endings).length);
  const repeat = follow(won, "new", ...crossing, ...treasure, "escape");
  assert.deepEqual(repeat.endings, won.endings);
});

test("tea heals a fall, zero hearts ends the run, retry resets the run but keeps endings", () => {
  const fall = ["bridge", "ledge", "cliff"];
  const hurt = follow(initial(["escape"]), ...fall);
  assert.equal(hurt.hp, 2);
  const healed = follow(hurt, "tree", "outside", "inn", "tea");
  assert.equal(healed.hp, 3);
  assert.ok(!view(healed).actions.some(a => a.to === "tea"));
  const lost = follow(hurt, ...fall, "bridge", "ledge");
  assert.equal(lost.scene, "lost");
  assert.equal(lost.hp, 0);
  const retry = follow(lost, "new");
  assert.deepEqual(retry, { ...initial(["escape"]), seal: retry.seal });
  assert.equal(weapon(retry), "徒手");
});

test("history retains the last 20 steps and invalid saves are rejected", () => {
  let state = follow(initial(), ...crossing, "carving");
  for (let i = 0; i < 25; i++) state = follow(state, "carving");
  assert.equal(state.steps, 30);
  assert.equal(state.log.length, 20);
  assert.ok(state.log.every(entry => entry.from === "方尖碑" && entry.to === "方尖碑"));
  assert.ok(valid(JSON.parse(JSON.stringify(state))));
  for (const invalid of [
    { hp: 0 }, { hp: 4 }, { scene: "unknown" }, { pick: 3 }, { seal: 5 }, { steps: -1 },
    { endings: ["lost"] }, { log: [...state.log, state.log[0]] },
    { log: [{ ...state.log[0], cmd: "a".repeat(24) }] },
  ]) assert.equal(valid({ ...state, ...invalid }), false);
});

test("spoken phrases resolve only to choices available in the current scene", () => {
  const start = initial();
  const cliff = view(start).actions;
  const bridge = view(follow(start, "bridge")).actions;
  const hall = view(follow(start, ...crossing, "carving", "hall")).actions;
  assert.equal(cliff[resolve("我想爬到那棵树上看看", cliff)].to, "tree");
  assert.equal(bridge[resolve("抓紧绳索！", bridge)].to, "wind");
  assert.equal(resolve("查看背包", cliff), "journal");
  assert.equal(resolve("怎么玩？", cliff), "help");
  assert.equal(resolve("我选第五扇门", hall), 4);
  assert.equal(resolve("第6项", hall), 5);
  for (const phrase of ["", "抓紧绳索", "第六个", "取武器", "我不想爬树", "取消", "上桥".repeat(50)]) {
    assert.equal(resolve(phrase, cliff), null, phrase);
  }
});

test("a compound request never triggers a partial action", () => {
  const actions = view(initial()).actions;
  const phrases = [
    "读木牌，爬树", "上桥；爬树", "爬树\n上桥", "爬树然后读木牌", "爬树或者上桥",
    "先爬树再走北边小路", "我要爬树，顺便看看背包", "把背包打开再上桥",
  ];
  assert.deepEqual(phrases.filter(phrase => resolve(phrase, actions) !== null), []);
});
