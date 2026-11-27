"""
Bir nechta ilmiy manbadan maqola qidirish va maqola nomini o'zbekchaga tarjima qilish.

To'g'ridan-to'g'ri qidiriladigan manbalar:
  - OpenAlex (250 mln+ ish; Crossref, CyberLeninka'ning DOI li maqolalari va boshqalar)
  - Zenodo (O'zbekiston konferensiya va jurnal maqolalari ko'p joylanadi)
  - arXiv
  - ACL Anthology (OpenAlex orqali, ACL nashriyoti filtri bilan)
  - journals.nuu.uz (O'zMU jurnallari, OJS qidiruvi)

Robotlarni to'sadigan yoki API si yo'q saytlar uchun (Google Scholar, ResearchGate,
eLibrary.ru, CyberLeninka, inLibrary.uz) tayyor qidiruv havolalari beriladi.
"""
import os
import re
import html
import asyncio
import logging
import urllib.parse
import xml.etree.ElementTree as ET
from typing import List, Dict, Any, Optional

import aiohttp

from article_service import (search_articles, OPENALEX_URL, OPENALEX_API_KEY, HEADERS,
                             SELECT_FIELDS, _parse_work)
from dissertation_plan import assign_paragraphs

logger = logging.getLogger(__name__)

ACL_PUBLISHER = "P4310320244"  # OpenAlex: Association for Computational Linguistics


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return " ".join(html.unescape(text).split())


def _article(**kw) -> Dict[str, Any]:
    base = {
        "id": "", "title": "", "authors": "Noma'lum muallif", "date": "", "journal": "",
        "doi": "", "pdf_url": None, "url": "", "is_oa": True, "cited_by": 0,
        "abstract": "", "scopus": False, "type": "", "source": "",
    }
    base.update(kw)
    return base


# ==================== Manbalar ====================

async def search_zenodo(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    params = {"q": query, "size": str(limit), "type": "publication"}
    try:
        async with aiohttp.ClientSession(headers=HEADERS) as s:
            async with s.get("https://zenodo.org/api/records", params=params,
                             timeout=aiohttp.ClientTimeout(total=20)) as r:
                if r.status != 200:
                    return []
                data = await r.json(content_type=None)
    except Exception as e:
        logger.warning(f"Zenodo xatosi: {e}")
        return []

    out = []
    for h in data.get("hits", {}).get("hits", []):
        md = h.get("metadata", {})
        pdf = next((f.get("links", {}).get("self") for f in h.get("files", [])
                    if str(f.get("key", "")).lower().endswith(".pdf")), None)
        authors = [c.get("name", "") for c in md.get("creators", []) if c.get("name")]
        out.append(_article(
            id=f"zenodo:{h.get('id')}",
            title=_clean(md.get("title"))[:250],
            authors=", ".join(authors[:3]) + (" va boshq." if len(authors) > 3 else "") or "Noma'lum muallif",
            date=md.get("publication_date", ""),
            journal=(md.get("journal") or {}).get("title") or "Zenodo",
            doi=f"https://doi.org/{h['doi']}" if h.get("doi") else "",
            pdf_url=pdf,
            url=h.get("links", {}).get("self_html") or f"https://zenodo.org/records/{h.get('id')}",
            abstract=_clean(md.get("description"))[:350],
            source="Zenodo",
        ))
    return out


# arXiv API foydalanish qoidasi: 3 soniyada ko'pi bilan 1 ta so'rov
_ARXIV_LOCK = asyncio.Lock()
_arxiv_last = 0.0


async def _arxiv_wait():
    global _arxiv_last
    loop = asyncio.get_running_loop()
    delay = _arxiv_last + 3.1 - loop.time()
    if delay > 0:
        await asyncio.sleep(delay)
    _arxiv_last = loop.time()


async def search_arxiv(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    words = [w for w in re.findall(r"\w+", query) if len(w) > 2][:6]
    if not words:
        return []
    q = " AND ".join(f"all:{w}" for w in words)
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": q, "max_results": str(limit), "sortBy": "relevance"})
    try:
        async with _ARXIV_LOCK:
            await _arxiv_wait()
            async with aiohttp.ClientSession(headers=HEADERS) as s:
                async with s.get(url, timeout=aiohttp.ClientTimeout(total=25)) as r:
                    if r.status != 200:
                        return []
                    text = await r.text()
    except Exception as e:
        logger.warning(f"arXiv xatosi: {e}")
        return []

    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    for e in root.findall("a:entry", ns):
        abs_url = (e.findtext("a:id", default="", namespaces=ns) or "").strip()
        authors = [a.findtext("a:name", default="", namespaces=ns) for a in e.findall("a:author", ns)]
        pdf = next((l.get("href") for l in e.findall("a:link", ns) if l.get("title") == "pdf"), None)
        out.append(_article(
            id=f"arxiv:{abs_url.rsplit('/', 1)[-1]}",
            title=_clean(e.findtext("a:title", default="", namespaces=ns))[:250],
            authors=", ".join(authors[:3]) + (" va boshq." if len(authors) > 3 else ""),
            date=(e.findtext("a:published", default="", namespaces=ns) or "")[:10],
            journal="arXiv",
            pdf_url=pdf,
            url=abs_url,
            abstract=_clean(e.findtext("a:summary", default="", namespaces=ns))[:350],
            type="preprint",
            source="arXiv",
        ))
    return out


async def search_acl(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """ACL Anthology maqolalari (OpenAlex'da ACL nashriyoti bo'yicha filtr)"""
    results = await search_articles(query, limit=limit,
                                    types="article|book-chapter|preprint|review",
                                    extra_filter=f"primary_location.source.publisher_lineage:{ACL_PUBLISHER}")
    for a in results:
        a["source"] = "ACL Anthology"
    return results


async def search_nuu(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """journals.nuu.uz (O'zMU jurnallari) — OJS sayt bo'yicha qidiruv"""
    url = "https://journals.nuu.uz/index.php/index/search/search?" + urllib.parse.urlencode({"query": query})
    try:
        async with aiohttp.ClientSession(headers=HEADERS) as s:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=25)) as r:
                if r.status != 200:
                    return []
                page = await r.text()
    except Exception as e:
        logger.warning(f"journals.nuu.uz xatosi: {e}")
        return []

    out = []
    for m in re.finditer(
        r'<a id="article-(\d+)" href="([^"]+)">\s*(.*?)\s*</a>(.*?)(?=<a id="article-|</ul>)',
        page, flags=re.S,
    ):
        art_id, href, title, rest = m.groups()
        authors = _clean(re.search(r'class="authors">(.*?)</div>', rest, re.S).group(1)) \
            if 'class="authors"' in rest else ""
        journal = href.split("/index.php/")[-1].split("/")[0] if "/index.php/" in href else ""
        out.append(_article(
            id=f"nuu:{art_id}",
            title=_clean(title)[:250],
            authors=authors.rstrip(",") or "Noma'lum muallif",
            journal=f"journals.nuu.uz ({journal})",
            url=href,
            source="journals.nuu.uz",
        ))
        if len(out) >= limit:
            break
    return out


CYBERLENINKA_SOURCE = "S4306401404"  # OpenAlex: CyberLeninka repozitoriysi


async def search_cyberleninka(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """
    CyberLeninka maqolalari. Sayt o'zi avtomatik qidiruvni to'sadi, lekin uning
    ~430 ming maqolasi OpenAlex'da indekslangan — shu orqali to'g'ridan-to'g'ri
    cyberleninka.ru havolasi olinadi.
    """
    params = {
        "search": " ".join(query.split()),
        "per_page": str(limit),
        "filter": f"locations.source.id:{CYBERLENINKA_SOURCE}",
        "select": SELECT_FIELDS + ",locations",
    }
    if OPENALEX_API_KEY:
        params["api_key"] = OPENALEX_API_KEY
    try:
        async with aiohttp.ClientSession(headers=HEADERS) as s:
            async with s.get(OPENALEX_URL, params=params, timeout=aiohttp.ClientTimeout(total=20)) as r:
                if r.status != 200:
                    return []
                data = await r.json(content_type=None)
    except Exception as e:
        logger.warning(f"CyberLeninka (OpenAlex) xatosi: {e}")
        return []

    out = []
    for w in data.get("results", []):
        a = _parse_work(w)
        for loc in w.get("locations") or []:
            if "cyberleninka.ru" in (loc.get("landing_page_url") or ""):
                a["url"] = loc["landing_page_url"]
                a["pdf_url"] = loc.get("pdf_url") or a.get("pdf_url")
                break
        a["source"] = "CyberLeninka"
        out.append(a)
    return out


async def search_openalex(query: str, limit: int = 5, from_date: Optional[str] = None) -> List[Dict[str, Any]]:
    results = await search_articles(query, limit=limit, from_date=from_date)
    for a in results:
        a["source"] = "OpenAlex"
    return results


SOURCE_FUNCS = {
    # CyberLeninka birinchi: takror chiqqanda cyberleninka.ru havolasi saqlanib qoladi
    "cyberleninka": search_cyberleninka,
    "openalex": search_openalex,
    "zenodo": search_zenodo,
    "arxiv": search_arxiv,
    "acl": search_acl,
    "nuu": search_nuu,
}


async def multi_search(queries: List[str], per_source: int = 3,
                       sources: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Bir nechta so'rov bo'yicha barcha manbalardan parallel qidirish, takrorlarni olib tashlash"""
    sources = sources or list(SOURCE_FUNCS)
    tasks = [SOURCE_FUNCS[src](q, per_source) for q in queries for src in sources]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    seen_ids, seen_titles, out = set(), set(), []
    for res in results:
        if isinstance(res, Exception):
            logger.warning(f"Manba xatosi: {res}")
            continue
        for a in res:
            key_title = re.sub(r"\W+", "", a["title"].lower())[:80]
            if not a["title"] or a["id"] in seen_ids or key_title in seen_titles:
                continue
            seen_ids.add(a["id"])
            seen_titles.add(key_title)
            out.append(a)
    return out


def add_paragraphs(articles: List[Dict[str, Any]], default: Optional[str] = None) -> List[Dict[str, Any]]:
    """Har maqolaga mos paragraf(lar)ni biriktirish"""
    for a in articles:
        codes = assign_paragraphs(a.get("title", ""), a.get("abstract", ""))
        # Maqola matni haqiqatan shu paragraf kalit so'zlariga mos keldimi
        a["paragraph_match"] = bool(default and default in codes)
        if default and default not in codes:
            codes = [default] + codes[:1]
        a["paragraphs"] = codes
    return articles


# ==================== Qo'lda qidirish havolalari ====================

def article_links(title: str) -> List[tuple]:
    """
    Bitta maqolani avtomatik qidirib bo'lmaydigan saytlarda nomi bo'yicha ochish havolalari.
    Google Scholar va ResearchGate — har doim; eLibrary — ruscha nomlar uchun;
    inLibrary.uz — o'zbekcha nomlar uchun.
    """
    t = " ".join((title or "").split())[:200]
    if not t:
        return []
    q = urllib.parse.quote_plus(f'"{t}"')
    plain = urllib.parse.quote_plus(t)
    links = [
        ("Google Scholar", f"https://scholar.google.com/scholar?q={q}"),
        ("ResearchGate", f"https://www.researchgate.net/search/publication?q={plain}"),
    ]
    lang = _guess_lang(t)
    if lang == "ru":
        links.append(("eLibrary", f"https://www.elibrary.ru/querybox.asp?querybox_name={plain}"))
    if lang == "uz":
        links.append(("inLibrary.uz", f"https://inlibrary.uz/index.php/search/search?query={plain}"))
    return links


def manual_search_links(query: str) -> List[tuple]:
    q = urllib.parse.quote_plus(query)
    return [
        ("Google Scholar", f"https://scholar.google.com/scholar?q={q}"),
        ("CyberLeninka", f"https://cyberleninka.ru/search?q={q}"),
        ("eLibrary.ru", f"https://www.elibrary.ru/querybox.asp?querybox_name={q}"),
        ("ResearchGate", f"https://www.researchgate.net/search/publication?q={q}"),
        ("inLibrary.uz", f"https://inlibrary.uz/index.php/search/search?query={q}"),
    ]


# ==================== O'zbekchaga tarjima ====================

_TRANSLATION_CACHE: Dict[str, Optional[str]] = {}
MYMEMORY_EMAIL = os.getenv("MYMEMORY_EMAIL", "").strip()

_UZ_MARKERS = re.compile(
    r"(o['ʻ‘’`]|g['ʻ‘’`]|\b(va|bilan|uchun|tilida|tilining|asarida|asaridagi|tahlili|xususiyatlari|"
    r"haqida|o'zbek|lug'at|leksik|so'z)\b|(lari|larning|dagi|ning)\b)", re.I)
_TR_MARKERS = re.compile(r"[ğışçöüİ]")


def _guess_lang(text: str) -> str:
    """Maqola nomi tilini taxmin qilish: uz / ru / tr / en"""
    if re.search(r"[а-яА-ЯёЁўЎқҚғҒҳҲ]", text):
        if re.search(r"[ўЎқҚғҒҳҲ]", text):
            return "uz"  # o'zbek kirill — tarjima shart emas
        return "ru"
    if len(_UZ_MARKERS.findall(text)) >= 2:
        return "uz"
    if _TR_MARKERS.search(text):
        return "tr"
    return "en"


async def translate_to_uzbek(text: str) -> Optional[str]:
    """
    Maqola nomini o'zbek (lotin) tiliga tarjima qiladi.
    Matn allaqachon o'zbekcha bo'lsa yoki tarjima bo'lmasa — None.
    """
    text = (text or "").strip()
    if not text:
        return None
    if text in _TRANSLATION_CACHE:
        return _TRANSLATION_CACHE[text]

    src = _guess_lang(text)
    if src == "uz":
        _TRANSLATION_CACHE[text] = None
        return None

    # MyMemory — rasmiy bepul tarjima API (kuniga ~5000 belgi; MYMEMORY_EMAIL berilsa ~50000)
    params = {"q": text[:480], "langpair": f"{src}|uz"}
    if MYMEMORY_EMAIL:
        params["de"] = MYMEMORY_EMAIL
    result = None
    try:
        async with aiohttp.ClientSession(headers=HEADERS) as s:
            async with s.get("https://api.mymemory.translated.net/get", params=params,
                             timeout=aiohttp.ClientTimeout(total=12)) as r:
                if r.status == 200:
                    data = await r.json(content_type=None)
                    if data.get("quotaFinished"):
                        logger.warning("MyMemory kunlik tarjima limiti tugadi")
                    translated = html.unescape((data.get("responseData") or {}).get("translatedText") or "")
                    if (data.get("responseStatus") == 200 and translated
                            and translated.lower() != text.lower()
                            and "MYMEMORY WARNING" not in translated.upper()):
                        result = translated.strip()
    except Exception as e:
        logger.debug(f"Tarjima xatosi: {e}")

    if len(_TRANSLATION_CACHE) > 3000:
        _TRANSLATION_CACHE.clear()
    _TRANSLATION_CACHE[text] = result
    return result


async def add_translations(articles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    sem = asyncio.Semaphore(5)

    async def one(a):
        async with sem:
            if "title_uz" not in a:
                a["title_uz"] = await translate_to_uzbek(a.get("title", ""))

    await asyncio.gather(*(one(a) for a in articles))
    return articles
