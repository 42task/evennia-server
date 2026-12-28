#!/bin/zsh
# 用系统隐藏输入框收集密钥。密钥不会进入命令行参数、游戏或 shell 历史。
set -eu
cd "${0:A:h}"
umask 077
mkdir -p .local
key=$(/usr/bin/osascript <<'APPLESCRIPT'
set hintText to "请粘贴在 platform.deepseek.com 申请的 API Key。" & return & return & "密钥将保存在本机项目的 .local/deepseek.key，仅当前用户可读写。之后可随时重跑此脚本更换。"
repeat
    set keyText to text returned of (display dialog hintText default answer "" with hidden answer with title "Evennia 掌柜 · DeepSeek" buttons {"取消", "保存"} default button "保存" cancel button "取消")
    if keyText starts with "sk-" and (count of keyText) > 12 and keyText does not contain space and keyText does not contain tab and keyText does not contain return and keyText does not contain linefeed then return keyText
    set hintText to "请粘贴完整的 sk- 开头的 API Key，不要带空格或引号。"
end repeat
APPLESCRIPT
) || exit 0
[[ -n "$key" ]] || exit 0
tempkey=$(mktemp .local/deepseek.key.XXXXXX)
trap 'unlink "$tempkey" 2>/dev/null || true' EXIT
print -rn -- "$key" > "$tempkey"
unset key
mv -f "$tempkey" .local/deepseek.key
trap - EXIT
echo "已保存掌柜密钥。进入游戏输入「掌柜 今晚还有空房吗？」即可，无需重启。"
