"""Names and appearances for Storm Coast characters."""

from secrets import choice


_SURNAMES = (
    "沈林顾陆苏叶谢江秦萧宋柳陈徐周方程唐何白"
    "许温乔楚梁钟黎燕傅池贺夏应段洛岳季薛余齐"
    "裴晏霍崔韩赵孟殷邵司严陶杨石李魏曹舒罗祁"
    "俞郑冯穆尹杜郁凌莫袁盛邱阮任向容卢贾易康"
    "姚曲欧邹彭马金戴祝谭章邓冉阎卓韦潘庄钱吴"
)
_GIVEN_NAMES = (
    "听潮 望舒 晚舟 知秋 云岚 见山 清和 临风 听雨 望川 青梧 知远 "
    "云帆 明澈 寒星 南枝 归舟 景行 千帆 一苇 长风 远航 晓舟 清越 "
    "沐风 星河 轻舟 观澜 怀瑾 栖迟 闻溪 松年 君竹 平野 暮云 予安 "
    "清晖 澄波 岁寒 书白 怀川 清浅 闻笛 知夏 霁月 照夜 明溪 问津 "
    "知微 临渊 行之 明远 清欢 映雪 念初 北辰 远山 云舒 望月 锦书 "
    "若水 归雁 竹青 少游 清源 南星 星野 千里 晓寒 载舟 疏桐 维舟 "
    "长安 疏影 云起 之遥 承安 听澜 怀远 飞鸿 之恒 明霁 见微 昭宁 "
    "安澜 照川 霜华 晨曦 月白 如初 予宁 一鸣 牧云 念舟 澄江 松风 "
    "知行 砚秋 泊舟 寻真 星沉 寄云 南乔 兰舟 以宁 若晴 听泉 云深 "
    "初晴 望海 临溪 秋白 山岚 青禾 长歌 鹤鸣 明珠 亭松 天阔 知意 "
    "朝雨 靖川 亦安 归帆 时雨 如晦 观海 照影 在野 远岫 若溪 书言 "
    "海棠 晓星 明河 渡川 晴晚 霁青 望春 乘风 景明 怀玉 知遥 松雪"
).split()

# The glasses draw the same headwear or hairstyle as the text description.
_PORTRAITS = (
    ("hood", "戴着深灰兜帽"),
    ("hat", "戴着宽檐竹斗笠"),
    ("topknot", "用木簪挽着高髻"),
    ("bandana", "红头巾在耳侧打了个结"),
    ("braids", "两条长辫垂在肩头"),
    ("plume", "毡帽上斜插着一根白羽"),
)
_HEADS = dict(_PORTRAITS)
_ROLES = ("引航员", "守灯人", "采药人", "绘图师", "信使", "寻宝客")
_DYES = ("朱红", "橙金", "松绿", "湖青", "海蓝", "藤紫", "蔷薇", "月白")
TRAVELER_FIELDS = frozenset(("name", "avatar", "identity", "color"))
_CLOTHES = (
    "身穿靛青短褂", "披着墨绿斗篷", "穿着洗得发白的蓝布衫", "披一领旧蓑衣",
    "身穿月白长衫", "穿着棕色皮背心", "披着暗红披风", "穿一身黑色劲装",
    "身穿竹青窄袖衫", "穿着铜扣灰呢外套",
)
_DETAILS = (
    "左眉尾有一道浅疤", "鼻梁上散着几颗雀斑", "笑起来有一对酒窝", "右眼下有颗小痣",
    "耳垂上坠着一枚银环", "颈间挂着一枚白贝壳", "手腕上系着五色绳", "腰间别着竹笛",
    "手背上刺着一只飞燕", "指间戴着一枚旧铜戒", "腰间挂着一枚鱼形玉佩", "眼睛是琥珀色的",
)


def random_name():
    return choice(_SURNAMES) + choice(_GIVEN_NAMES)


def valid_traveler(data):
    """Only accept complete combinations from the glasses' local generator."""
    if (not isinstance(data, dict) or data.keys() != TRAVELER_FIELDS
            or not all(isinstance(value, str) for value in data.values())):
        return False
    name = data["name"]
    return (
        len(name) == 3 and name[0] in _SURNAMES and name[1:] in _GIVEN_NAMES
        and data["avatar"] in _HEADS and data["identity"] in _ROLES and data["color"] in _DYES
    )


def selected_appearance(traveler):
    """Compose the description here, never from user-supplied free text."""
    head = _HEADS[traveler["avatar"]]
    return f"{head}，身穿{traveler['color']}色的衣服。{choice(_DETAILS)}。"


def random_appearance():
    avatar, head = choice(_PORTRAITS)
    return avatar, f"{head}，{choice(_CLOTHES)}。{choice(_DETAILS)}。"
