"""Translate the existing tutorial in place. Run once with the server offline.

Run from mygame with ../.venv/bin/python -m world.localize. The IDs identify
this particular world. Abort atomically on an unrelated map, never rebuild it.
"""

# Keep each original key as an alias when assigning its Chinese name.
LABELS = {
    2: ("Limbo", "虚空大厅", "大厅"),
    3: ("Intro", "序章", "起点"),
    4: ("tutorial", "教学之旅", "教学", "进入教学", "开始", "序章", "教程"),
    5: ("Leaving Tutorial", "暂别旅途"),
    6: ("exit tutorial", "离开教学", "离开", "返回", "退出教学"),
    7: ("start again", "重新开始", "重来", "开始", "再来一次"),
    8: ("exit", "返回大厅", "离开", "大厅", "返回", "出口"),
    9: ("Cliff by the coast", "风暴海崖", "海崖"),
    10: ("begin adventure", "开始冒险", "开始", "出发", "冒险", "风暴海崖", "海崖"),
    11: ("Old well", "古井", "井", "老井", "水井"),
    12: ("Wooden sign", "木牌", "牌", "牌子", "告示牌", "路牌"),
    13: ("gnarled old tree", "扭曲的老树", "老树", "树", "大树", "古树"),
    14: ("Outside Evennia Inn", "临河客栈外", "店外"),
    15: ("northern path", "北边小路", "北", "小路", "北路", "客栈", "临河客栈", "临河客栈外"),
    16: ("back to cliff", "返回海崖", "南", "海崖", "风暴海崖", "返回"),
    17: ("The Evennia Inn", "临河客栈", "客栈", "旅店"),
    18: ("enter", "进店", "进", "进入", "进去", "进门", "客栈", "临河客栈"),
    19: ("leave", "出店", "出", "离开", "出去", "出门", "店外", "临河客栈外"),
    20: ("barrel", "武器桶", "木桶", "桶"),
    21: ("The old bridge", "深渊吊桥", "吊桥"),
    22: ("old bridge", "踏上吊桥", "桥", "旧桥", "深渊吊桥", "吊桥", "东", "上桥", "过桥"),
    23: ("Protruding ledge", "崖壁石台", "石台"),
    24: ("Underground passages", "地下通道", "地道"),
    25: ("hole into cliff", "钻洞", "洞", "洞口", "进洞", "山洞", "地下通道", "通道"),
    26: ("climb the chain", "攀链", "爬", "爬铁链", "铁链", "锁链", "上", "攀爬", "海崖"),
    27: ("Dark cell", "漆黑地牢", "地牢", "牢房"),
    28: ("root-covered wall", "树根石墙", "密道", "暗门", "穿墙", "裂缝", "墙", "树根", "根", "石墙", "墙缝", "走密道"),
    29: ("Ruined gatehouse", "残破门楼", "门楼"),
    30: ("Bridge over the abyss", "深渊吊桥", "桥", "吊桥", "西", "上桥", "过桥"),
    31: ("Along inner wall", "内城墙下", "城墙"),
    32: ("Standing archway", "穿过拱门", "南", "拱门", "内城墙下", "城墙"),
    33: ("ruined gatehouse", "残破门楼", "北", "门楼"),
    34: ("Corner of castle ruins", "城堡一角"),
    35: ("castle corner", "城堡一角", "东", "拐角", "墙角"),
    36: ("gatehouse", "残破门楼", "西", "门楼"),
    37: ("obelisk", "方尖碑", "石碑", "碑"),
    38: ("Ghostly apparition", "幽灵", "鬼", "鬼魂", "亡灵", "鬼影", "雾气"),
    39: ("foggy tentacles", "雾之触手", "触手"),
    40: ("Overgrown courtyard", "荒芜庭院", "庭院"),
    41: ("courtyard", "荒芜庭院", "南", "庭院", "院子"),
    42: ("castle corner", "城堡一角", "北", "拐角", "墙角"),
    43: ("along inner wall", "内城墙下", "西", "城墙", "内墙"),
    44: ("overgrown courtyard", "荒芜庭院", "东", "庭院", "院子"),
    45: ("The ruined temple", "神殿遗迹", "神殿"),
    46: ("ruined temple", "神殿遗迹", "东", "神殿", "进殿", "进入"),
    47: ("overgrown courtyard", "荒芜庭院", "西", "庭院", "出去", "出殿"),
    48: ("Antechamber", "墓前厅", "前厅"),
    49: ("stairs down", "走下石阶", "楼梯", "台阶", "石阶", "下", "下楼", "墓前厅"),
    50: ("up the stairs to ruined temple", "走上石阶", "神殿", "神殿遗迹", "楼梯", "台阶", "上", "上楼", "石阶"),
    51: ("Blue bird tomb", "蓝鸟墓"),
    52: ("Blue bird tomb", "蓝鸟墓", "鸟", "蓝鸟", "蓝", "青鸟"),
    53: ("Tomb of woman on horse", "女骑手墓"),
    54: ("Tomb of woman on horse", "女骑手墓", "马", "女骑手", "骑马", "骑手"),
    55: ("Tomb of the crowned queen", "戴冠王后墓"),
    56: ("Tomb of the crowned queen", "戴冠王后墓", "王后", "王冠", "王后墓", "女王", "皇冠"),
    57: ("Tomb of the shield", "盾牌墓"),
    58: ("Tomb of the shield", "盾牌墓", "盾牌", "盾"),
    59: ("Tomb of the hero", "英雄墓"),
    60: ("Tomb of the hero", "英雄墓", "英雄", "骑士", "怪物", "野兽"),
    61: ("Ancient tomb", "古墓", "墓室"),
    62: ("back to antechamber", "返回前厅", "前厅", "墓前厅", "返回", "回去"),
    63: ("Stone sarcophagus", "石棺", "棺材", "棺", "棺椁"),
    64: ("End of tutorial", "旅途终章", "终章"),
    65: ("Exit tutorial", "结束旅程", "结束", "离开", "出口", "离开教学", "终章", "旅途终章"),
    66: ("exit back to Limbo", "返回大厅", "离开", "大厅", "虚空大厅", "返回", "出口"),
}
OLD_PACKAGE = "evennia.contrib.tutorials.tutorial_world."
NEW_PACKAGE = "world.tutorial."


def install():
    from django.db import transaction
    from evennia.objects.models import ObjectDB
    from world.story_zh import STORY

    with transaction.atomic():
        if set(LABELS) != set(STORY):
            raise ValueError("缺少教学世界的翻译条目。")
        for number, (english, chinese, *aliases) in LABELS.items():
            row = ObjectDB.objects.filter(pk=number)
            key, path, cmdsets = row.values_list("db_key", "db_typeclass_path", "db_cmdset_storage").get()
            if key not in (english, chinese):
                raise ValueError(f"对象 #{number} 与原地图不符，取消迁移。")
            row.update(
                db_key=chinese,
                db_typeclass_path=path.replace(OLD_PACKAGE, NEW_PACKAGE),
                db_cmdset_storage=cmdsets.replace(OLD_PACKAGE, NEW_PACKAGE) if cmdsets else cmdsets,
            )

        for number, (english, chinese, *aliases) in LABELS.items():
            obj = ObjectDB.objects.get(pk=number)
            obj.aliases.add([english, *aliases])
            values = STORY[number].copy()
            if number == 38 and obj.db.is_dead:
                values["desc"] = values["desc_dead"]
            for key, value in values.items():
                if obj.attributes.get(key) != value:
                    obj.attributes.add(key, value)

        # Existing player-owned gear or a light source acquired before localization.
        from world.tutorial.objects import WEAPON_PROTOTYPES
        from evennia.contrib.tutorials.tutorial_world.objects import WEAPON_PROTOTYPES as old_gear

        originals = {data["key"]: tag for tag, data in old_gear.items() if "key" in data}
        for obj in ObjectDB.objects.filter(db_typeclass_path__startswith=OLD_PACKAGE):
            old = obj.key
            path = obj.db_typeclass_path.replace(OLD_PACKAGE, NEW_PACKAGE)
            cmdsets = (obj.db_cmdset_storage or "").replace(OLD_PACKAGE, NEW_PACKAGE)
            if old in originals:
                item = WEAPON_PROTOTYPES[originals[old]]
                obj.key = item["key"]
                obj.db.desc = item["desc"]
                obj.aliases.add(item.get("aliases", []))
            elif path.endswith(".LightSource"):
                obj.key = "木片"
                obj.db.desc = "一片沾着树脂的木片，可以用来照明。"
            if old != obj.key:
                obj.aliases.add(old)
            ObjectDB.objects.filter(pk=obj.pk).update(db_typeclass_path=path, db_cmdset_storage=cmdsets)
        keeper = ObjectDB.objects.get(pk=1)
        for character in ObjectDB.objects.filter(db_key__in=("Keeper", "Traveler"), db_typeclass_path="typeclasses.characters.Character"):
            character.aliases.add(character.get_display_name(character))
        if keeper.db.desc == "This is User #1.":
            keeper.db.desc = "守望者在这里照看每一位启程的旅人。"


if __name__ == "__main__":
    import os
    import django
    import evennia

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.conf.settings")
    django.setup()
    evennia._init()
    install()
    print(f"教学世界已汉化，共核对 {len(LABELS)} 个对象。")
