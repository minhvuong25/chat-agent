"""Keyword retrieval (BM25-lite) over resource/knowledge/*.md|txt.

ponytail: no embeddings (local Ollama embedding crashes on this machine, and shop policies are
a few pages). Swap in the Chroma store in chromaClient.py when the corpus outgrows this.
"""
import math
import os
import re
from collections import Counter
from functools import cache
from pathlib import Path

from utils.text import tokens

# KNOWLEDGE_DIR env var lets tests run against a throwaway copy
KNOWLEDGE_DIR = Path(os.environ.get("KNOWLEDGE_DIR") or Path(__file__).resolve().parents[3] / "resource" / "knowledge")


MAX_CHUNK = 900  # characters; merged paragraphs under one heading stop growing here
DOCX_BOOST = 1.5  # ponytail: a ranking nudge, not a hard override; phase 4 flags real conflicts for the owner


def display_name(fname: str) -> str:
    """'a.docx.md' -> 'a.docx'; 'web-shop.vn-ab12cd34.web.md' -> 'web: shop.vn'."""
    if fname.endswith((".docx.md", ".pdf.md")):
        return fname.removesuffix(".md")
    if fname.endswith(".web.md"):
        return "web: " + fname.removeprefix("web-").removesuffix(".web.md").rsplit("-", 1)[0]
    return fname


def shop_dir(shop: str) -> Path:
    """'default' keeps the original folder; other shops get resource/knowledge/<shop>/ (keys are validated slugs)."""
    return KNOWLEDGE_DIR if shop == "default" else KNOWLEDGE_DIR / shop


@cache
def _chunks(shop: str = "default") -> list[tuple[str, str, Counter, str]]:
    out = []
    for f in sorted(shop_dir(shop).glob("*")):
        if f.suffix not in (".md", ".txt") or not f.is_file():
            continue
        heading, url = "", ""
        for block in re.split(r"\n\s*\n", f.read_text(encoding="utf-8-sig")):
            block = block.strip()
            if not block or block.startswith(">"):
                continue
            for line in block.splitlines():
                if line.startswith("#"):
                    heading = line.lstrip("# ").strip()
                elif line.startswith("> http"):  # crawled pages carry their address right under the title
                    url = line[2:].strip()
            text = f"{heading}\n{block}" if not block.startswith("#") else block
            # blocks that follow each other under the same heading belong together (a product page is title, price,
            # description in separate paragraphs): merge them so the price is retrieved with its product name
            if out and out[-1][0] == f.name and out[-1][3] == heading and not block.startswith("#") and len(out[-1][1]) + len(block) <= MAX_CHUNK:
                out[-1] = (f.name, out[-1][1] + "\n" + block, None, heading, url)
            else:
                out.append((f.name, text, None, heading, url))
    return [(src, text, Counter(tokens(text)), url) for src, text, _, _, url in out]


def search(query: str, k: int = 3, shop: str = "default") -> list[dict]:
    chunks, q = _chunks(shop), set(tokens(query))
    if not chunks or not q:
        return []
    df = Counter(t for _, _, c, _ in chunks for t in c)
    n = len(chunks)
    scored = []
    for src, text, c, url in chunks:
        s = sum((1 + math.log(c[t])) * math.log(1 + n / df[t]) for t in q if t in c)
        if s > 0:
            s *= DOCX_BOOST if src.endswith('.docx.md') else 1  # the owner's docx wins on the same topic
            scored.append((s, src, text, url))
    # "url" is set for crawled web pages ("" otherwise): the chat shows it as a clickable source under the answer
    top = sorted(scored, reverse=True)[:k]
    # "relevance" = score / best score: the chat only cites sources close to the best match, not every weak hit
    return [{"source": display_name(src), "url": url, "relevance": round(s / top[0][0], 2), "text": text} for s, src, text, url in top]


def add_faq(question: str, answer: str, shop: str = "default") -> None:
    """Append an admin-written Q&A to the knowledge folder and refresh the cache."""
    q = " ".join(question.split())[:300]
    a = "\n".join(line.lstrip("# ").rstrip() for line in answer.strip().splitlines())[:2000]  # no fake headings
    if not q or not a:
        raise ValueError("question and answer are required")
    FAQ_FILE = shop_dir(shop) / "faq-bo-sung.md"
    FAQ_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not FAQ_FILE.exists():
        FAQ_FILE.write_text("> Mục này do quản trị viên thêm từ trang Chưa trả lời.\n\n", encoding="utf-8")
    with FAQ_FILE.open("a", encoding="utf-8") as f:
        f.write(f"# {q}\n{a}\n\n")
    _chunks.cache_clear()  # ponytail: clears every shop cache; fine until shops are many
