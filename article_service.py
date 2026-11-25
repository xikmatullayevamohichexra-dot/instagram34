"""
Ilmiy maqolalarni qidirish, yuklash va dissertatsiya mavzusi bo'yicha
yangi maqolalarni kuzatish xizmati.

Manba: OpenAlex (https://openalex.org) — 250 mln+ ilmiy ish, bepul API,
ochiq (Open Access) PDF havolalari bilan.
"""
import os
import json
import uuid
import asyncio
import logging
from datetime import date, timedelta
from typing import List, Dict, Any, Optional

import aiohttp

logger = logging.getLogger(__name__)

OPENALEX_URL = "https://api.openalex.org/works"
OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY", "").strip()
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DissertationArticleBot/1.0)"}

DATA_DIR = os.getenv("DATA_DIR") or os.path.join(os.path.dirname(__file__), "data")
os.makedirs(DATA_DIR, exist_ok=True)
SUBS_FILE = os.path.join(DATA_DIR, "subscriptions.json")

SELECT_FIELDS = (
    "id,display_name,publication_date,publication_year,doi,authorships,"
    "best_oa_location,primary_location,open_access,abstract_inverted_index,cited_by_count"
)

# ==================== Callback uchun qisqa ID kesh ====================

ARTICLE_CACHE: Dict[str, Dict[str, Any]] = {}


def cache_article(article: Dict[str, Any]) -> str:
    short_id = uuid.uuid4().hex[:12]
    ARTICLE_CACHE[short_id] = article
    if len(ARTICLE_CACHE) > 1000:
        ARTICLE_CACHE.pop(next(iter(ARTICLE_CACHE)), None)
    return short_id


def get_cached_article(short_id: str) -> Optional[Dict[str, Any]]:
    return ARTICLE_CACHE.get(short_id)


# ==================== OpenAlex qidiruvi ====================

def _abstract_from_index(inv: Optional[Dict[str, List[int]]], max_len: int = 350) -> str:
    """OpenAlex 'abstract_inverted_index' dan oddiy matn tiklash"""
    if not inv:
        return ""
    positions = []
    for word, idxs in inv.items():
        for i in idxs:
            positions.append((i, word))
    positions.sort()
    text = " ".join(w for _, w in positions)
    if len(text) > max_len:
        text = text[:max_len].rsplit(" ", 1)[0] + "…"
    return text


def _parse_work(work: Dict[str, Any]) -> Dict[str, Any]:
    authors = [
        a.get("author", {}).get("display_name")
        for a in (work.get("authorships") or [])
        if a.get("author", {}).get("display_name")
    ]
    author_str = ", ".join(authors[:3]) + (" va boshq." if len(authors) > 3 else "")

    best = work.get("best_oa_location") or {}
    primary = work.get("primary_location") or {}
    source = (primary.get("source") or best.get("source") or {}) or {}

    pdf_url = best.get("pdf_url") or primary.get("pdf_url")
    landing = (
        best.get("landing_page_url")
        or primary.get("landing_page_url")
        or work.get("doi")
        or work.get("id")
    )

    return {
        "id": work.get("id", ""),
        "title": (work.get("display_name") or "Nomsiz maqola").strip()[:250],
        "authors": author_str or "Noma'lum muallif",
        "date": work.get("publication_date") or str(work.get("publication_year") or ""),
        "journal": source.get("display_name") or "",
        "doi": work.get("doi") or "",
        "pdf_url": pdf_url,
        "url": landing,
        "is_oa": bool((work.get("open_access") or {}).get("is_oa")),
        "cited_by": work.get("cited_by_count") or 0,
        "abstract": _abstract_from_index(work.get("abstract_inverted_index")),
    }


async def search_articles(
    query: str,
    limit: int = 5,
    from_date: Optional[str] = None,
    newest_first: bool = False,
    only_oa: bool = False,
) -> List[Dict[str, Any]]:
    """
    Maqolalarni qidirish.
    from_date — 'YYYY-MM-DD', shu sanadan keyin chiqqanlar.
    newest_first — True bo'lsa eng yangilari birinchi, aks holda eng mos keladiganlari.
    """
    query = " ".join(query.split())
    if not query:
        return []

    filters = []
    if from_date:
        filters.append(f"from_publication_date:{from_date}")
    if only_oa:
        filters.append("is_oa:true")
    # Faqat maqola/kitob bo'limi/dissertatsiya kabi ilmiy turlar
    filters.append("type:article|book-chapter|dissertation|preprint|review")

    params = {
        "search": query,
        "per_page": str(min(max(limit, 1), 25)),
        "select": SELECT_FIELDS,
        "filter": ",".join(filters),
    }
    if newest_first:
        params["sort"] = "publication_date:desc"
    if OPENALEX_API_KEY:
        params["api_key"] = OPENALEX_API_KEY

    try:
        async with aiohttp.ClientSession(headers=HEADERS) as session:
            async with session.get(
                OPENALEX_URL, params=params, timeout=aiohttp.ClientTimeout(total=20)
            ) as resp:
                if resp.status != 200:
                    logger.error(f"OpenAlex status {resp.status}: {(await resp.text())[:300]}")
                    return []
                data = await resp.json(content_type=None)
    except Exception as e:
        logger.error(f"OpenAlex so'rovida xatolik: {e}")
        return []

    return [_parse_work(w) for w in data.get("results", [])]


async def download_pdf(url: str, dest_path: str, max_size_mb: int = 50) -> Optional[int]:
    """
    PDF ni yuklab olish. Qaytaradi: baytlar soni, -1 (juda katta) yoki None (xato / PDF emas).
    """
    try:
        return await _download_pdf_once(url, dest_path, max_size_mb, verify_ssl=True)
    except aiohttp.ClientConnectorCertificateError:
        # Ko'p universitet saytlarida SSL sertifikat zanjiri to'liq emas —
        # ochiq PDF uchun sertifikat tekshiruvisiz qayta urinib ko'ramiz
        try:
            return await _download_pdf_once(url, dest_path, max_size_mb, verify_ssl=False)
        except Exception as e:
            return _fail(url, dest_path, e)
    except Exception as e:
        return _fail(url, dest_path, e)


def _fail(url: str, dest_path: str, e: Exception) -> Optional[int]:
    _safe_remove(dest_path)
    if isinstance(e, OverflowError):
        return -1
    logger.warning(f"PDF yuklanmadi ({url}): {type(e).__name__} {e}")
    return None


async def _download_pdf_once(url: str, dest_path: str, max_size_mb: int, verify_ssl: bool) -> Optional[int]:
    max_bytes = max_size_mb * 1024 * 1024
    total = 0
    head = b""
    checked = False
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        async with session.get(
            url, timeout=aiohttp.ClientTimeout(total=120), allow_redirects=True,
            ssl=True if verify_ssl else False
        ) as resp:
            if resp.status != 200:
                return None
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit() and int(cl) > max_bytes:
                raise OverflowError
            with open(dest_path, "wb") as f:
                async for chunk in resp.content.iter_chunked(64 * 1024):
                    if not checked:
                        head += chunk
                        if len(head.lstrip()) < 5:
                            continue
                        # Ko'p saytlar PDF o'rniga HTML sahifa qaytaradi
                        if not head.lstrip().startswith(b"%PDF"):
                            raise ValueError("Javob PDF emas")
                        checked = True
                        chunk, head = head, b""
                    total += len(chunk)
                    if total > max_bytes:
                        raise OverflowError
                    f.write(chunk)
    return total if checked and total > 0 else None


def _safe_remove(path: str):
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


# ==================== Obunalar (dissertatsiya mavzulari) ====================

_subs_lock = asyncio.Lock()


def _load_subs() -> Dict[str, Any]:
    if os.path.exists(SUBS_FILE):
        try:
            with open(SUBS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Obunalar faylini o'qib bo'lmadi: {e}")
    return {}


def _save_subs(data: Dict[str, Any]):
    tmp = SUBS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, SUBS_FILE)


def seed_from_env():
    """
    Render bepul tarifida disk har qayta ishga tushganda tozalanadi.
    Shuning uchun OWNER_ID va DISSERTATION_TOPICS muhit o'zgaruvchilaridan
    asosiy mavzular har safar tiklanadi.
    """
    owner = os.getenv("OWNER_ID", "").strip()
    topics = [t.strip() for t in os.getenv("DISSERTATION_TOPICS", "").split(";") if t.strip()]
    if not owner or not topics:
        return
    data = _load_subs()
    user = data.setdefault(owner, {"topics": [], "seen": []})
    for t in topics:
        if t not in user["topics"]:
            user["topics"].append(t)
    _save_subs(data)
    logger.info(f"{len(topics)} ta dissertatsiya mavzusi muhit o'zgaruvchisidan yuklandi.")


async def add_topic(user_id: int, topic: str) -> bool:
    async with _subs_lock:
        data = _load_subs()
        user = data.setdefault(str(user_id), {"topics": [], "seen": []})
        if topic in user["topics"] or len(user["topics"]) >= 10:
            return False
        user["topics"].append(topic)
        _save_subs(data)
        return True


async def remove_topic(user_id: int, index: int) -> Optional[str]:
    async with _subs_lock:
        data = _load_subs()
        user = data.get(str(user_id))
        if not user or not (0 <= index < len(user["topics"])):
            return None
        removed = user["topics"].pop(index)
        _save_subs(data)
        return removed


def get_topics(user_id: int) -> List[str]:
    return _load_subs().get(str(user_id), {}).get("topics", [])


async def find_new_for_user(user_id: int, days: int = 14, per_topic: int = 5,
                            mark_seen: bool = True) -> List[Dict[str, Any]]:
    """Foydalanuvchi mavzulari bo'yicha hali yuborilmagan yangi maqolalarni topish"""
    topics = get_topics(user_id)
    if not topics:
        return []
    from_date = (date.today() - timedelta(days=days)).isoformat()

    async with _subs_lock:
        seen = set(_load_subs().get(str(user_id), {}).get("seen", []))

    found: List[Dict[str, Any]] = []
    for topic in topics:
        results = await search_articles(topic, limit=15, from_date=from_date, newest_first=True)
        new = [a for a in results if a["id"] and a["id"] not in seen]
        for a in new[:per_topic]:
            a["topic"] = topic
            seen.add(a["id"])
            found.append(a)
        await asyncio.sleep(1)  # API ga yumshoq munosabat

    if mark_seen and found:
        async with _subs_lock:
            data = _load_subs()
            user = data.setdefault(str(user_id), {"topics": topics, "seen": []})
            # Oxirgi 2000 ta ID saqlanadi
            user["seen"] = list(dict.fromkeys(user.get("seen", []) + [a["id"] for a in found]))[-2000:]
            _save_subs(data)
    return found


def all_subscribed_users() -> List[int]:
    return [int(uid) for uid, u in _load_subs().items() if u.get("topics")]
