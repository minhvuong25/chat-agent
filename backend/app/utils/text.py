import re
import unicodedata


def fold(s: str) -> str:
    """lowercase + strip Vietnamese diacritics so 'áo thun' matches 'ao thun'"""
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def tokens(s: str) -> list[str]:
    return re.findall(r"\w+", fold(s))


# filler words (folded) that would make product search match everything
STOP = {"co", "khong", "nao", "con", "hang", "mua", "cho", "toi", "minh", "shop", "la", "de", "di",
        "gia", "bao", "nhieu", "cua", "va", "cac", "nhung", "mot", "muon", "xem", "can", "tim", "ban"}


def keywords(s: str) -> list[str]:
    t = tokens(s)
    return [w for w in t if w not in STOP] or t
