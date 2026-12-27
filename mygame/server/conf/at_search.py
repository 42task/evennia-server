"""Player-facing object search messages, with no internal or legacy aliases."""

def at_search_result(matches, caller, query="", quiet=False, **kwargs):
    if len(matches) == 1:
        return matches[0]
    if quiet:
        return None
    query = {"weapon": "武器", "me": "自己"}.get(query, query)
    if not matches:
        message = kwargs.get("nofound_string") or f"这里找不到「{query}」。"
        if message.startswith("You aren't carrying "):
            message = f"背包里没有「{query}」。"
        caller.msg(message)
        return None
    names = [obj.get_display_name(caller) if hasattr(obj, "get_display_name") else query for obj in matches]
    options = "、".join(f"{i}-{name}" for i, name in enumerate(names, 1))
    caller.msg(f"「{query}」有多个匹配。请用完整名称或编号选择，比如 {options}。")
    return None
