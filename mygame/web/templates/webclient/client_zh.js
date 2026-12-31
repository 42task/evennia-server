// Keep GoldenLayout identifiers, routing tags and saved layout names intact.
// Translate only the client controls. The game supplies its own Chinese text.
(() => {
    "use strict";

    const translations = new Map(Object.entries({
        Main: "主窗口", input: "指令", Options: "设置", Untitled: "新窗口",
        close: "关闭", maximise: "最大化", minimise: "还原", "open in new window": "在新窗口打开",
        "additional tabs": "更多标签页", "Main - drag to desired position.": "拖动主窗口可调整位置",
        "Input - The last input in the layout is always the default.": "最后一个指令栏是默认输入位置",
        "Click and drag tabs to make new panes": "拖动标签页即可分出新窗口",
        Evennia: "引擎主页", "Webclient Settings:": "网页客户端设置",
        "Don't echo prompts to the main text area": "隐藏主窗口里的重复提示",
        "Popup notification": "弹出通知", "Play a sound": "播放提示音",
        "Restricted Browser-in-Browser:": "内嵌网页", "Open Game Website": "打开游戏主页",
        "Message Routing:": "消息分流", "New Regex/Tag Pair": "添加正则表达式与标签",
        "Font Selection:": "字体与字号", "Monospace": "等宽字体",
        "GoldenLayout Options:": "窗口布局", "Activate a new layout:": "切换布局",
        "Save current layout as (best if used when logged in):": "当前布局另存为（建议登录后保存）",
        "Close Options and Save": "保存并关闭设置",
        "Enable multimedia image (png/gif/etc) messages": "显示图片消息",
        "Enable multimedia audio (mp3) messages": "启用音频消息",
        "Enable multimedia video (h264 .mp4) messages": "启用视频消息",
        "Prefer server-side generated direct-HTML messages over old-school ASCII text": "优先显示服务器排版的消息",
        "Enable client-side Evennia ASCII message rendering": "在浏览器中处理纯文本消息的颜色和格式",
        all: "全部", untagged: "未分类", testing: "测试", look: "观察", help: "帮助",
        inventory: "背包", say: "交谈", whisper: "私语", pose: "动作", command: "指令",
        text: "文字", channels: "频道", channel: "频道", system: "系统", combat: "战斗",
        Newlines: "另起一行", Append: "接在末尾", Replace: "替换内容",
    }));
    const controls = [
        ".lm_title", ".lm_header [title]", ".accordion div", ".accordion label", ".accordion a",
        ".accordion input", ".accordion option", "#typelist label", "#updatelist label",
        "#renameboxin", "#optionsbutton", ".inputfield", ".inputsend", ".player-is-typing",
    ].join(",");

    function translate(el) {
        if (el.closest(".content, .prompt")) return;
        if (el.title && translations.has(el.title)) el.title = translations.get(el.title);
        for (const node of el.childNodes) {
            if (node.nodeType !== Node.TEXT_NODE) continue;
            const text = node.data.trim();
            if (translations.has(text)) node.data = node.data.replace(text, translations.get(text));
            if (el.matches(".player-is-typing")) node.data = node.data.replace(/ is typing…$/, "正在输入…");
        }
        if (el.matches(".inputfield")) {
            el.placeholder = "输入指令，例如「看」或「帮助」，按回车发送";
            el.setAttribute("aria-label", "游戏指令");
        } else if (el.matches(".inputsend")) {
            el.textContent = "发送";
        } else if (el.id === "optionsbutton") {
            el.title = "设置";
        } else if (el.matches("input.goldenlayout")) {
            // The plugin looks up layouts by the original button value.
            if (el.value === "default" && !el.hidden) {
                const button = document.createElement("button");
                button.type = "button";
                button.textContent = "默认布局";
                button.addEventListener("click", () => el.click());
                el.hidden = true;
                el.after(button);
            }
        } else if (el.matches("input[type=button]") && translations.has(el.value)) {
            el.value = translations.get(el.value);
        } else if (el.matches("input.regex, input.tag")) {
            el.placeholder = el.matches(".regex") ? "正则表达式" : "消息标签";
        } else if (el.id === "layoutName") {
            if (el.value === "default") el.value = "";
            el.placeholder = "输入新布局名称";
        } else if (el.id === "renameboxin" && translations.has(el.value)) {
            el.value = translations.get(el.value);
        }
    }

    // Panes and their menus can be created after login or restored from local storage.
    const chrome = new MutationObserver(records => {
        for (const change of records) {
            if (change.target.closest(".content, .prompt")) continue;
            for (const node of change.addedNodes) {
                if (node.nodeType !== Node.ELEMENT_NODE) continue;
                if (node.matches(controls)) translate(node);
                node.querySelectorAll(controls).forEach(translate);
            }
        }
    });
    document.addEventListener("DOMContentLoaded", () => {
        chrome.observe(document.body, {subtree: true, childList: true});
        document.querySelectorAll(controls).forEach(translate);
        document.querySelectorAll("body > .err:not(#noscript)").forEach(el => {
            if (el.textContent.includes("library not found")) el.textContent = "客户端组件加载失败，请检查网络后刷新。";
        });
    });

    // Install the hooks before Evennia binds its handlers at document ready.
    if (!window.plugin_handler) return;
    const handler = window.plugin_handler;
    const keydown = handler.onKeydown;
    handler.onKeydown = event => {
        // Let the input method select a candidate without submitting the command.
        if (event.originalEvent?.isComposing || (event.which === 229 && event.target !== document.body)) return;
        keydown(event);
        if (event.which === 13 && !event.shiftKey && event.target.matches?.(".inputfield")
            && document.activeElement === document.body) {
            event.target.focus();
        }
    };

    const send = handler.onSend;
    handler.onSend = line => {
        if (Evennia.isConnected()) return send(line);
        if (Evennia.connection?.isRetrying?.()) {
            handler.onText(["正在自动重连，这条指令未发送。请在连接恢复后重新输入。"], {cls: "sys"});
            return;
        }
        if (window.confirm("与游戏的连接已断开。要重新连接吗？")) {
            handler.onText(["正在重新连接，请稍后再发送指令。"], {cls: "sys"});
            Evennia.connect();
        }
    };
    handler.onConnectionClose = (args, kwargs) => {
        for (const plugin of Object.values(window.plugins)) plugin.onConnectionClose?.(args, kwargs);
        handler.onText([kwargs?.retrying
            ? "连接中断，正在自动重连。切换线路后可能需要重新登录。"
            : "与游戏的连接已断开。按回车可以重新连接。"], {cls: "err"});
    };
    plugins.defaultout.onUnknownCmd = () => {
        handler.onText(["客户端收到了无法处理的消息。"], {cls: "err"});
        return true;
    };
})();
