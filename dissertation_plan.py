"""
Dissertatsiya rejasi: paragraflar, ular bo'yicha qidiruv so'rovlari va
maqolani paragrafga biriktirish uchun kalit so'zlar.

Mavzu: O'zbek tili korpusida "Devonu lug'otit turk" asarini lingvistik teglash
va leksikografik tadqiqi.
"""
import re
from typing import Dict, List, Optional

DISSERTATION_TITLE = (
    "O'zbek tili korpusida \"Devonu lug'otit turk\" asarini lingvistik teglash "
    "va leksikografik tadqiqi"
)

# queries  — paragraf bo'yicha manbalardan qidirish uchun (ingliz/rus/o'zbek)
# keywords — maqola nomi va annotatsiyasidan paragrafni aniqlash uchun (kichik harfda, so'z boshi)
PARAGRAPHS: List[Dict] = [
    {
        "code": "1.1",
        "title": "Korpus lingvistikasida tarixiy (diaxron) korpuslar va ularning tipologiyasi",
        "queries": ["historical diachronic corpus typology", "diachronic corpus historical texts",
                    "диахронический корпус исторических текстов", "tarixiy korpus"],
        "keywords": ["historical corpus", "historical corpora", "diachronic corp", "diachronic",
                     "corpus typology", "types of corpora", "reference corpus", "national corpus",
                     "диахрон", "исторический корпус", "исторических текстов", "типология корпус",
                     "tarixiy korpus", "diaxron", "milliy korpus", "korpus turlari"],
    },
    {
        "code": "1.2",
        "title": "Lingvistik teglash: turlari, teglar to'plamlari va annotatsiya standartlari",
        "queries": ["linguistic annotation tagset standards", "part-of-speech tagging Uzbek",
                    "Universal Dependencies Turkic treebank", "морфологическая разметка корпуса",
                    "korpus lingvistik teglash"],
        "keywords": ["annotation", "annotated", "tagset", "tag set", "tagging", "tagger", "pos tag",
                     "part-of-speech", "part of speech", "universal dependencies", "treebank", "tei",
                     "разметк", "аннотац", "теггинг", "annotatsiya", "teglash", "teg", "razmetka"],
    },
    {
        "code": "1.3",
        "title": "\"Devonu lug'otit turk\"ning o'rganilish tarixi va nashrlari; korpus uchun manba tanlash mezonlari",
        "queries": ["Diwan Lughat al-Turk", "Mahmud Kashgari", "Devonu lug'otit turk",
                    "Диван лугат ат-турк Махмуд Кашгари"],
        "keywords": ["diwan lugh", "divan lugh", "divanu lug", "dīwān", "devonu lug", "devoni lug",
                     "kashgar", "kâşgar", "kaşgar", "koshg'ar", "koshgar", "qoshg'ar", "кашгар",
                     "диван лугат", "девону", "edition", "manuscript", "nashr", "qo'lyozma"],
    },
    {
        "code": "2.1",
        "title": "Devon matnining tuzilishi va korpus birliklari: lug'at maqolasi, misol, maqol, she'r",
        "queries": ["Kashgari proverbs poems Diwan", "dictionary entry structure medieval Turkic dictionary",
                    "пословицы Диван лугат ат-турк", "Devonu lug'otit turk maqollar"],
        "keywords": ["proverb", "poem", "poetry", "verse", "dictionary entry", "entries", "lemma",
                     "microstructure", "macrostructure", "пословиц", "стих", "словарн стать",
                     "maqol", "she'r", "lug'at maqola", "matal", "hikmat"],
    },
    {
        "code": "2.2",
        "title": "Eski turkiy leksika uchun so'z turkumi va morfologik teglar tizimini ishlab chiqish",
        "queries": ["Old Turkic morphology", "morphological analyzer Turkic languages",
                    "Old Turkic parts of speech", "древнетюркский язык морфология",
                    "eski turkiy til so'z turkumlari"],
        "keywords": ["old turkic", "old uyghur", "karakhanid", "qarakhanid", "morpholog", "suffix",
                     "affix", "word class", "parts of speech", "древнетюрк", "караханид", "морфолог",
                     "eski turkiy", "qadimgi turkiy", "qoraxoniy", "so'z turkum", "morfolog", "qo'shimcha"],
    },
    {
        "code": "2.3",
        "title": "Qo'shimcha annotatsiya qatlamlari (lahja, transkripsiya, asl yozuv, tarjima) va teglash sifatini baholash",
        "queries": ["inter-annotator agreement corpus annotation", "multi-layer annotation historical corpus",
                    "transliteration transcription historical Turkic texts", "Kashgari Turkic dialects"],
        "keywords": ["inter-annotator", "annotator agreement", "kappa", "evaluation", "multi-layer",
                     "multilayer", "transcription", "transliteration", "dialect", "parallel corpus",
                     "arabic script", "диалект", "транскрипц", "транслитерац",
                     "lahja", "sheva", "transkripsiya", "transliteratsiya", "arab yozuv"],
    },
    {
        "code": "3.1",
        "title": "Devon leksikasining miqdoriy-statistik tahlili: chastota, so'z turkumlari va lahjalar bo'yicha taqsimot",
        "queries": ["frequency analysis Old Turkic vocabulary", "quantitative lexical statistics corpus",
                    "частотный анализ лексики тюркских", "leksikaning statistik tahlili"],
        "keywords": ["frequency", "statistic", "quantitative", "distribution", "word count",
                     "частот", "статистич", "количествен", "chastota", "statistik", "miqdoriy"],
    },
    {
        "code": "3.2",
        "title": "Omonimiya, ko'p ma'nolilik va variantlilikning korpus vositasidagi tadqiqi",
        "queries": ["homonymy polysemy Turkic languages", "polysemy Old Turkic", "lexical variation corpus",
                    "омонимия многозначность тюркских", "omonimiya ko'p ma'nolilik"],
        "keywords": ["homonym", "polysem", "ambiguity", "variant", "variation", "synonym",
                     "омоним", "многознач", "полисем", "вариант", "omonim", "ko'p ma'no", "polisem",
                     "variant", "sinonim"],
    },
    {
        "code": "3.3",
        "title": "Devon leksikasining hozirgi o'zbek tili bilan diaxron qiyosi va tarixiy lug'at modeli",
        "queries": ["historical dictionary model", "historical lexicography Turkic",
                    "diachronic comparison Old Turkic modern Uzbek", "исторический словарь узбекского языка",
                    "o'zbek tilining tarixiy lug'ati"],
        "keywords": ["historical dictionary", "historical lexicograph", "etymolog", "modern uzbek",
                     "diachronic comparison", "lexicograph", "исторический словар",
                     "этимолог", "лексикограф", "tarixiy lug'at", "etimolog", "leksikograf",
                     "hozirgi o'zbek"],
    },
]

PARAGRAPH_BY_CODE = {p["code"]: p for p in PARAGRAPHS}


def _norm(text: str) -> str:
    text = (text or "").lower()
    # O'zbekcha apostrof variantlarini bir xil qilish
    return re.sub(r"[ʻʼ‘’`´]", "'", text)


def assign_paragraphs(title: str, abstract: str = "", max_results: int = 2) -> List[str]:
    """
    Maqola nomi va annotatsiyasi bo'yicha eng mos paragraf(lar) kodini qaytaradi.
    Nomdagi moslik annotatsiyadagidan 3 barobar qimmatroq.
    """
    t, a = _norm(title), _norm(abstract)
    scores = []
    for p in PARAGRAPHS:
        score = 0
        for kw in p["keywords"]:
            if kw in t:
                score += 3
            if a and kw in a:
                score += 1
        if score:
            scores.append((score, p["code"]))
    if not scores:
        return []
    scores.sort(reverse=True)
    best = scores[0][0]
    # Ikkinchi paragraf faqat birinchisiga yaqin bo'lsa ko'rsatiladi
    return [code for s, code in scores[:max_results] if s >= max(3, best * 0.6)]


def paragraph_label(code: str) -> Optional[str]:
    p = PARAGRAPH_BY_CODE.get(code)
    return f"{p['code']}. {p['title']}" if p else None
