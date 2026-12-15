"""受控证据挂接及消融。卡片仅接受人工核验并通过权限审查的输入。"""

from collections import defaultdict

CHANNELS = ("E1", "E2", "E3", "E4", "E5")


def audited(cards, excluded=()):
    seen = set()
    accepted = []
    for c in cards:
        if c["channel"] not in CHANNELS or c["id"] in seen:
            raise ValueError("未知证据通道或重复卡号")
        seen.add(c["id"])
        if c["channel"] in excluded:
            continue
        if c["channel"] != "E1":
            if any(
                c.get(k) is not True
                for k in ("reviewed", "authorized", "masked", "independent")
            ):
                raise ValueError("证据未审核或可能循环论证")
            if not all(
                c.get(k) for k in ("source", "family", "locator", "excerpt", "polarity")
            ):
                raise ValueError("缺少出处或反证说明")
            if c["polarity"] not in ("support", "against", "neutral"):
                raise ValueError("证据方向错误")
            if c["channel"] == "E5" and not c.get("anchor"):
                raise ValueError("音韵缺少独立锚点")
        accepted.append(c)
    return accepted


def fusion(cards, excluded=()):
    groups = defaultdict(list)
    for c in audited(cards, excluded):
        if (
            c.get("polarity", "support") == "support"
            and c["label"] not in groups[c["channel"]]
        ):
            groups[c["channel"]].append(c["label"])
    weights = defaultdict(float)
    for candidates in groups.values():
        for rank, label in enumerate(candidates, 1):
            weights[label] += 1 / (60 + rank)
    return sorted(weights.items(), key=lambda pair: (-pair[1], pair[0]))


def ablate(cards):
    return {
        c: fusion(cards, [c]) for c in CHANNELS if any(x["channel"] == c for x in cards)
    }


def visible_cards(cards):
    fields = ["channel", "label", "similarity", "excerpt", "polarity", "anchor"]
    return [{k: c[k] for k in fields if k in c} for c in audited(cards)]
