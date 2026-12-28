#!/bin/zsh
set -e
cd "${0:A:h}"
source .venv/bin/activate
cd mygame
evennia start
url='http://127.0.0.1:4001/webclient/'
for n in {1..30}; do
    if /usr/bin/curl --noproxy '*' -fs --max-time 2 -o /dev/null "$url"; then
        echo "教学世界已启动。需要登录时，请查看项目下的 .local/本机登录.txt。"
        /usr/bin/open "$url"
        exit 0
    fi
    sleep 1
done
echo "网页暂时无法访问，请检查 mygame/server/logs 下的日志。"
exit 1
