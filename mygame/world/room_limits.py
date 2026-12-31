"""Stable tutorial room numbers, shared by settings and the map router."""

# The first room in each group is the root for indexing additional copies.
PUBLIC_ROOMS = {
    "foyer": (2, 3, 5, 64),
    "coast": (9, 14, 17),
    "passage": (21, 23, 24, 27),
    "castle": (29, 31, 34, 40, 45, 48, 61),
}
REGION_OF = {number: area for area, rooms in PUBLIC_ROOMS.items() for number in rooms}


def parse_capacities(value):
    """Read e.g. 9=5,17=4. Reject unknown rooms rather than ignoring typos."""
    result = {}
    if value.strip():
        for field in value.split(","):
            key, _, size = field.partition("=")
            if not key.strip().isdecimal() or not size.strip().isdecimal():
                raise ValueError("STORM_ROOM_CAPACITIES 应使用房间编号和人数，如 9=5,17=4。")
            number, limit = int(key), int(size)
            if number not in REGION_OF or number in result or limit < 1:
                raise ValueError(f"无效或重复的公共房间容量配置 {field!r}。")
            result[number] = limit
    return result
