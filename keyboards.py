from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton


def get_main_keyboard() -> ReplyKeyboardMarkup:
    """Asosiy menyu klaviaturasi"""
    kb = [
        [
            KeyboardButton(text="🎓 Ilmiy maqolalar")
        ],
        [
            KeyboardButton(text="📚 Kitob Yuklash"),
            KeyboardButton(text="🤖 AI Suhbat")
        ],
        [
            KeyboardButton(text="ℹ️ Yordam")
        ]
    ]
    return ReplyKeyboardMarkup(
        keyboard=kb,
        resize_keyboard=True,
        input_field_placeholder="Quyidagi tugmalardan birini tanlang..."
    )


def get_ai_keyboard() -> ReplyKeyboardMarkup:
    """AI suhbat bo'limi klaviaturasi"""
    kb = [
        [
            KeyboardButton(text="🔄 Yangi suhbat"),
            KeyboardButton(text="🔙 Bosh menyu")
        ]
    ]
    return ReplyKeyboardMarkup(
        keyboard=kb,
        resize_keyboard=True,
        input_field_placeholder="Savolingizni yozing..."
    )


def get_book_keyboard() -> ReplyKeyboardMarkup:
    """Kitob qidirish bo'limi klaviaturasi"""
    kb = [
        [
            KeyboardButton(text="🔙 Bosh menyu")
        ]
    ]
    return ReplyKeyboardMarkup(
        keyboard=kb,
        resize_keyboard=True,
        input_field_placeholder="Kitob nomi yoki muallifini kiriting..."
    )


def get_book_actions_keyboard(
    short_id: str,
    has_pdf: bool = True,
    has_epub: bool = False,
    web_url: str = None
) -> InlineKeyboardMarkup:
    """Kitobni yuklab olish yoki onlayn o'qish inline tugmalari"""
    buttons = []
    download_row = []

    if has_pdf:
        download_row.append(
            InlineKeyboardButton(text="📥 PDF", callback_data=f"dl_book:pdf:{short_id}")
        )
    if has_epub:
        download_row.append(
            InlineKeyboardButton(text="📥 EPUB", callback_data=f"dl_book:epub:{short_id}")
        )

    if download_row:
        buttons.append(download_row)

    if web_url:
        buttons.append([
            InlineKeyboardButton(text="📖 Onlayn o'qish", url=web_url)
        ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)



def get_article_keyboard(scopus_only: bool = False) -> ReplyKeyboardMarkup:
    """Ilmiy maqolalar bo'limi klaviaturasi"""
    kb = [
        [
            KeyboardButton(text="📑 Paragraflar bo'yicha")
        ],
        [
            KeyboardButton(text="🆕 Yangi maqolalar"),
            KeyboardButton(text="📚 So'nggi 10 yil")
        ],
        [
            KeyboardButton(text="📖 Darslik va qo'llanmalar"),
            KeyboardButton(text="🎯 Mavzu qo'shish")
        ],
        [
            KeyboardButton(text="📗 Faqat Scopus: yoqiq" if scopus_only else "📗 Faqat Scopus: o'chiq"),
            KeyboardButton(text="📋 Mening mavzularim")
        ],
        [
            KeyboardButton(text="🔙 Bosh menyu")
        ]
    ]
    return ReplyKeyboardMarkup(
        keyboard=kb,
        resize_keyboard=True,
        input_field_placeholder="Maqola mavzusi yoki kalit so'zlarni yozing..."
    )


def get_article_actions_keyboard(short_id: str, has_pdf: bool, url: str = None,
                                 extra_links: list = None) -> InlineKeyboardMarkup:
    """Maqolani PDF yuklash, saytda ochish va boshqa saytlarda nomi bo'yicha topish tugmalari"""
    rows, row = [], []
    if has_pdf:
        row.append(InlineKeyboardButton(text="📥 PDF yuklash", callback_data=f"dl_art:{short_id}"))
    if url and url.startswith("http"):
        row.append(InlineKeyboardButton(text="🔗 Manbani ochish", url=url))
    if row:
        rows.append(row)
    row = []
    for name, link in extra_links or []:
        row.append(InlineKeyboardButton(text=f"🔎 {name}", url=link))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_decade_topics_keyboard(topics: list, prefix: str = "dek") -> InlineKeyboardMarkup:
    """Mavzu tanlash tugmalari (prefix: dek — so'nggi 10 yil, mat — darsliklar)"""
    buttons = [[InlineKeyboardButton(text="📚 Barcha mavzular", callback_data=f"{prefix}:a:1")]]
    buttons += [
        [InlineKeyboardButton(text=f"🎯 {t[:45]}", callback_data=f"{prefix}:{i}:1")]
        for i, t in enumerate(topics)
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_decade_next_keyboard(topic_key: str, page: int, prefix: str = "dek") -> InlineKeyboardMarkup:
    """Keyingi sahifa tugmasi"""
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="➡️ Yana ko'rsatish", callback_data=f"{prefix}:{topic_key}:{page + 1}")
    ]])


def get_paragraphs_keyboard(paragraphs: list) -> InlineKeyboardMarkup:
    """Dissertatsiya paragraflarini tanlash tugmalari"""
    buttons = [
        [InlineKeyboardButton(text=f"{p['code']}. {p['title'][:50]}", callback_data=f"par:{p['code']}:1")]
        for p in paragraphs
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_manual_links_keyboard(links: list, extra: list = None) -> InlineKeyboardMarkup:
    """Google Scholar, CyberLeninka, eLibrary, ResearchGate, inLibrary havolalari"""
    rows, row = [], []
    for name, url in links:
        row.append(InlineKeyboardButton(text=f"🔎 {name}", url=url))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    if extra:
        rows.extend(extra)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_topics_keyboard(topics: list) -> InlineKeyboardMarkup:
    """Mavzularni o'chirish tugmalari"""
    buttons = [
        [InlineKeyboardButton(text=f"❌ {t[:40]}", callback_data=f"del_topic:{i}")]
        for i, t in enumerate(topics)
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)
