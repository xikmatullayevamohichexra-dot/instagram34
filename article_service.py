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
    "id,display_name,type,publication_date,publication_year,doi,authorships,"
    "best_oa_location,primary_location,open_access,abstract_inverted_index,cited_by_count"
)

# ==================== Scopus jurnallari ro'yxati ====================
# scopus_issn.txt — Scopus'da indekslangan (yoki ilgari indekslangan) jurnallar ISSN'lari.
# Manba: Wikidata "Scopus source ID" (P1156) xususiyatiga ega jurnallar.

def _load_scopus_issns() -> set:
    path = os.path.join(os.path.dirname(__file__), "scopus_issn.txt")
    try:
        with open(path, "r", encoding="utf-8") as f:
            issns = {line.strip().upper() for line in f if line.strip()}
        logger.info(f"Scopus ro'yxati yuklandi: {len(issns)} ISSN")
        return issns
    except FileNotFoundError:
        logger.warning("scopus_issn.txt topilmadi — Scopus belgisi o'chirilgan")
        return set()


SCOPUS_ISSNS = _load_scopus_issns()


def is_scopus_source(source: Dict[str, Any]) -> bool:
    if not source or not SCOPUS_ISSNS:
        return False
    issns = list(source.get("issn") or [])
    if source.get("issn_l"):
        issns.append(source["issn_l"])
    return any(str(i).upper() in SCOPUS_ISSNS for i in issns)


def scopus_first(articles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Scopus jurnallaridagi maqolalarni ro'yxat boshiga chiqarish (tartib saqlanadi)"""
    return sorted(articles, key=lambda a: not a.get("scopus"))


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
        "scopus": is_scopus_source(primary.get("source") or {}),
        "type": work.get("type") or "",
    }


async def search_articles(
    query: str,
    limit: int = 5,
    from_date: Optional[str] = None,
    newest_first: bool = False,
    only_oa: bool = False,
    page: int = 1,
    types: Optional[str] = None,
    extra_filter: Optional[str] = None,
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
    filters.append("type:" + (types or "article|book-chapter|dissertation|preprint|review"))
    if extra_filter:
        filters.append(extra_filter)

    params = {
        "search": query,
        "per_page": str(min(max(limit, 1), 100)),
        "page": str(max(page, 1)),
        "select": SELECT_FIELDS,
        "filter": ",".join(filters),
    }
    if newest_first:
        params["sort"] = "publication_date:desc"
    if OPENALEX_API_KEY:
        params["api_key"] = OPENALEX_API_KEY

    data = None
    for attempt in range(3):
        try:
            async with aiohttp.ClientSession(headers=HEADERS) as session:
                async with session.get(
                    OPENALEX_URL, params=params, timeout=aiohttp.ClientTimeout(total=20)
                ) as resp:
                    if resp.status == 429 and attempt < 2:
                        # So'rovlar limiti — biroz kutib qayta urinamiz
                        await asyncio.sleep(6 * (attempt + 1))
                        continue
                    if resp.status != 200:
                        logger.error(f"OpenAlex status {resp.status}: {(await resp.text())[:300]}")
                        return []
                    data = await resp.json(content_type=None)
                    break
        except Exception as e:
            logger.error(f"OpenAlex so'rovida xatolik: {e}")
            return []
    if data is None:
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


def get_scopus_only(user_id: int) -> bool:
    return bool(_load_subs().get(str(user_id), {}).get("scopus_only", False))


async def set_scopus_only(user_id: int, value: bool):
    async with _subs_lock:
        data = _load_subs()
        user = data.setdefault(str(user_id), {"topics": [], "seen": []})
        user["scopus_only"] = value
        _save_subs(data)


def get_topics(user_id: int) -> List[str]:
    return _load_subs().get(str(user_id), {}).get("topics", [])


async def find_new_for_user(user_id: int, days: int = 14, per_topic: int = 5,
                            mark_seen: bool = True, scopus_only: bool = False) -> List[Dict[str, Any]]:
    """Foydalanuvchi mavzulari bo'yicha hali yuborilmagan yangi maqolalarni topish"""
    topics = get_topics(user_id)
    if not topics:
        return []
    from_date = (date.today() - timedelta(days=days)).isoformat()

    async with _subs_lock:
        seen = set(_load_subs().get(str(user_id), {}).get("seen", []))

    found: List[Dict[str, Any]] = []
    for topic in topics:
        results = await search_articles(topic, limit=50 if scopus_only else 25,
                                        from_date=from_date, newest_first=True)
        new = [a for a in results if a["id"] and a["id"] not in seen]
        if scopus_only:
            new = [a for a in new if a.get("scopus")]
        new = scopus_first(new)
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


# Darslik, qo'llanma, monografiya, ma'lumotnoma va dissertatsiyalar
MATERIAL_TYPES = "book|book-chapter|reference-entry|dissertation"


async def search_materials(query: str, limit: int = 6, page: int = 1) -> List[Dict[str, Any]]:
    """Ochiq (Open Access) kitob, darslik, qo'llanma va dissertatsiyalarni qidirish"""
    return await search_articles(query, limit=limit, page=page, only_oa=True, types=MATERIAL_TYPES)
