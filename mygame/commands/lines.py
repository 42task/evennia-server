"""Public lines, friend lookup and consent-based party castle entry."""

from django.conf import settings
from evennia import Command

from world import lines, parties


LINE_HELP = (
    f"海崖、客栈外和客栈共用海岸分线，公共古堡单独计数。每线最多 {settings.STORM_LINE_CAPACITY} 人。\n"
    f"公共房间默认上限 {settings.STORM_ROOM_CAPACITY} 人。房间或线路满员会自动分流到同一地点。\n"
    "输入「分线」查看人数，用「换线 2」或「换线 角色名」去同一区域的另一条线。换线只改变线路，地点不变。\n"
    "同场景同线才能见面、说话和赠物。跨线可用「频道 公共 = 大家好」或「私信 账号名 = 你好」。\n"
    "组队后各自过桥进入队伍古堡。若已到公共门楼，可输入「进副本」。输入「帮助 组队」查看邀请方式。"
)


class CmdLines(Command):
    key = "分线"
    aliases = ["线路", "换线", "切线", "进副本", "进入副本"]
    arg_regex = r"\s|$"

    def func(self):
        caller = self.caller
        here = lines.place(caller.location)
        choice = self.args.strip()
        if self.cmdname in ("进副本", "进入副本"):
            if not parties.party_id(caller):
                self.msg("请先组队。输入「帮助 组队」查看方法。")
            elif not here or here.region != "castle" or here.number != 29:
                self.msg("请先到公共古堡的残破门楼。组队后过桥可直接进入队伍副本。")
            else:
                caller.move_to(caller.location, move_type="party_enter")
        elif choice:
            self.msg(lines.switch(caller, choice))
        elif not here:
            self.msg("这里是公共场景。抵达风暴海崖或古堡后可输入「分线」查看线路。")
        elif here.region == "party":
            self.msg("古堡 · 队伍副本\n输入「队伍」查看队友。离队会回到公共门楼。")
        else:
            counts, rooms = lines.occupancy(here.region, here.number)
            limit = lines.room_capacity(here.number)
            rows = [f"|c{here.label}|n"]
            for line in lines.available(here.region):
                size = counts[line]
                full = "　房间已满" if rooms[line] >= limit else (
                    "　线路已满" if size >= settings.STORM_LINE_CAPACITY else ""
                )
                rows.append(f"{line} 线　此房 {rooms[line]}/{limit} 人　区域 {size}/{settings.STORM_LINE_CAPACITY} 人{full}")
            if here.region == "coast" or (here.region == "castle" and here.number == 29):
                rows.append("输入「换线 线号」或「换线 角色名」。")
            else:
                rows.append("仅可在海岸或公共古堡的残破门楼手动换线。")
            self.msg("\n".join(rows))
