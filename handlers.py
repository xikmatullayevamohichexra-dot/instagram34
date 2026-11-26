import os
import re
import html
import uuid
import asyncio
import logging
from datetime import date
from typing import Optional
from aiogram import Router, F
from aiogram.types import Message, FSInputFile, CallbackQuery, InlineKeyboardButton
from aiogram.filters import CommandStart, Command, CommandObject
from aiogram.enums import ChatAction
from aiogram.fsm.context import FSMContext

from downloader import download_instagram_video
from ai_service import ask_ai, clear_history
from book_service import (
    search_books,
    get_book_available_files,
    download_file_to_disk,
    get_cached_book,
    DOWNLOAD_DIR
)
from article_service import (
    search_articles,
    download_pdf,
    cache_article,
    get_cached_article,
    add_topic,
    remove_topic,
    get_topics,
    find_new_for_user,
    all_subscribed_users,
    get_scopus_only,
    set_scopus_only,
    scopus_first,
    search_materials,
)
from sources import multi_search, add_paragraphs, add_translations, manual_search_links
from dissertation_plan import PARAGRAPHS, PARAGRAPH_BY_CODE, paragraph_label
from keyboards import (
    get_article_keyboard,
    get_article_actions_keyboard,
    get_topics_keyboard,
    get_decade_topics_keyboard,
    get_decade_next_keyboard,
    get_manual_links_keyboard,
    get_paragraphs_keyboard,
    get_main_keyboard,
    get_ai_keyboard,
    get_book_keyboard,
    get_book_actions_keyboard
)
from states import BotStates

logger = logging.getLogger(__name__)
router = Router()

# Instagram havolalarini aniqlash uchun regex
INSTAGRAM_REGEX = re.compile(
    r'(https?://(?:www\.)?instagram\.com/(?:p|reel|reels|tv)/[A-Za-z0-9_\-]+[^\s]*)'
)


def chunk_text(text: str, max_size: int = 4000) -> list[str]:
    """Uzun matnlarni Telegram chekloviga ko'ra (4096 belgi) bo'laklarga ajratish"""
    chunks = []
    while len(text) > max_size:
        split_idx = text.rfind("\n", 0, max_size)
        if split_idx == -1:
            split_idx = text.rfind(" ", 0, max_size)
        if split_idx == -1:
            split_idx = max_size
        chunks.append(text[:split_idx])
        text = text[split_idx:].lstrip()
    if text:
        chunks.append(text)
    return chunks


# ==================== BUYRUQLAR (COMMANDS) ====================

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user_name = message.from_user.first_name if message.from_user else "Foydalanuvchi"
    text = (
        f"Assalomu alaykum, <b>{user_name}</b>! 👋\n\n"
        "Men sizning ko'p funksiyali yordamchingizman:\n"
        "🎬 <b>Instagram Video Yuklash:</b> Reels yoki Post havolasini yuboring.\n"
        "📚 <b>Kitob Yuklash:</b> Sevimli kitobingiz nomi yoki muallifini qidiring va yuklab oling (PDF, EPUB).\n"
        "🎓 <b>Ilmiy maqolalar:</b> Dissertatsiya mavzungizga oid maqolalarni qidiring, PDF yuklang va yangi chiqqanlarini avtomatik oling.\n"
        "🤖 <b>AI Suhbat:</b> Istalgan savolingizni bering, sun'iy intellekt javob beradi.\n\n"
        "<i>Quyidagi menyudan kerakli bo'limni tanlang:</i>"
    )
    await message.answer(text, reply_markup=get_main_keyboard(), parse_mode="HTML")


@router.message(Command("help"))
@router.message(F.text == "ℹ️ Yordam")
async def cmd_help(message: Message):
    text = (
        "<b>📖 Botdan foydalanish bo'yicha qo'llanma:</b>\n\n"
        "1️⃣ <b>Instagram videolarni yuklash:</b>\n"
        "• Instagram'da videoni 'Ulashish' (Share) -> 'Havoladan nusxa olish' (Copy link) qiling.\n"
        "• Botga havolani yuboring va video bir necha soniyada tayyor bo'ladi.\n\n"
        "2️⃣ <b>Kitob qidirish va yuklash:</b>\n"
        "• <b>📚 Kitob Yuklash</b> tugmasini bosing.\n"
        "• Kitob nomi yoki muallifini kiriting (masalan: <i>Alisher Navoiy</i> yoki <i>Sherlock Holmes</i>).\n"
        "• Chiqqan natijalardan <b>📥 PDF</b> yoki <b>📥 EPUB</b> tugmasini bosib to'g'ridan-to'g'ri Telegram'da yuklab oling.\n\n"
        "3️⃣ <b>Ilmiy maqolalar (dissertatsiya uchun):</b>\n"
        "• <b>🎓 Ilmiy maqolalar</b> tugmasini bosing va kalit so'z yozing — maqolalar va PDF chiqadi.\n"
        "• <b>🎯 Mavzu qo'shish</b> — dissertatsiya mavzungizni saqlang (yoki <code>/mavzu matn</code>).\n"
        "• Bot yangi chiqqan maqolalarni muntazam tekshirib, o'zi yuboradi. <code>/yangi</code> — hozir tekshirish.\n\n"
        "4️⃣ <b>AI Suhbat (Sun'iy intellekt):</b>\n"
        "• <b>🤖 AI Suhbat</b> tugmasini bosing yoki to'g'ridan-to'g'ri savolingizni yozing.\n"
        "• AI sizning savollaringizga (matematika, dasturlash, tarjima, maslahatlar) javob beradi.\n"
        "• Suhbatni tozalash uchun <b>🔄 Yangi suhbat</b> tugmasidan foydalaning."
    )
    await message.answer(text, parse_mode="HTML")


@router.message(F.text == "📥 Video Yuklash")
async def btn_video_download(message: Message, state: FSMContext):
    await state.clear()
    text = (
        "📥 <b>Instagram Video Yuklash:</b>\n\n"
        "Iltimos, yuklamoqchi bo'lgan <b>Reels</b>, <b>Post</b> yoki <b>Video</b> havolasini yuboring.\n\n"
        "<i>Misol: https://www.instagram.com/reel/C.../</i>"
    )
    await message.answer(text, parse_mode="HTML")


# ==================== KITOB QIDIRISH VA YUKLASH BO'LIMI ====================

@router.message(Command("book"))
@router.message(Command("kitob"))
@router.message(F.text == "📚 Kitob Yuklash")
async def enter_book_search(message: Message, state: FSMContext):
    await state.set_state(BotStates.book_search)
    text = (
        "📚 <b>Elektron kitoblar qidirish va yuklash bo'limi!</b>\n\n"
        "Istalgan kitob nomi yoki muallifini yozing (o'zbek, rus yoki ingliz tillarida).\n\n"
        "<i>Masalan:</i>\n"
        "• <code>Alisher Navoiy</code>\n"
        "• <code>O'tkan kunlar</code>\n"
        "• <code>Sherlock Holmes</code>\n"
        "• <code>Python programming</code>\n"
        "• <code>Dostoyevskiy</code>"
    )
    await message.answer(text, reply_markup=get_book_keyboard(), parse_mode="HTML")


@router.message(BotStates.book_search, F.text == "🔙 Bosh menyu")
async def exit_book_search(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🏠 Asosiy menyuga qaytdingiz.",
        reply_markup=get_main_keyboard()
    )


@router.message(BotStates.book_search, F.text)
async def handle_book_search_query(message: Message, state: FSMContext):
    query = message.text.strip()
    if not query:
        return

    status_msg = await message.answer(f"🔍 <i>\"{query}\" bo'yicha kitoblar qidirilmoqda...</i>", parse_mode="HTML")
    await message.bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)

    try:
        books = await search_books(query, limit=5)
        if not books:
            await status_msg.edit_text(
                f"❌ <b>\"{query}\"</b> bo'yicha hech qanday kitob topilmadi.\n\n"
                "💡 <i>Tavsiya:</i>\n"
                "• Kitob nomini yoki muallif familiyasini boshqacha yozib ko'ring\n"
                "• Lotin yoki Kirill yozuvida sinab ko'ring (masalan, <i>Navoiy</i> yoki <i>Навоий</i>)\n"
                "• Asosiy kalit so'zlarni qisqaroq yozing.",
                parse_mode="HTML"
            )
            return

        await status_msg.edit_text(
            f"📚 <b>\"{query}\"</b> bo'yicha topilgan kitoblar ({len(books)} ta):\n"
            f"<i>Kerakli kitob ostidagi tugmani bosib yuklab oling:</i>",
            parse_mode="HTML"
        )

        for idx, book in enumerate(books, 1):
            short_id = book.get("short_id")
            title = book.get("title")
            author = book.get("author")
            year = f" ({book['year']})" if book.get("year") else ""
            web_url = book.get("url")

            kb = get_book_actions_keyboard(
                short_id=short_id,
                has_pdf=True,
                has_epub=True,
                web_url=web_url
            )

            book_text = (
                f"📖 <b>{idx}. {title}</b>\n"
                f"✍️ Muallif: <i>{author}</i>{year}"
            )
            await message.answer(book_text, reply_markup=kb, parse_mode="HTML")

    except Exception as e:
        logger.error(f"Kitob qidirishda xatolik: {e}")
        await status_msg.edit_text(
            "❌ Kitob qidirishda kutilmagan xatolik yuz berdi. Iltimos, keyinroq qayta urinib ko'ring.",
            parse_mode="HTML"
        )


@router.callback_query(F.data.startswith("dl_book:"))
async def handle_book_download(callback: CallbackQuery):
    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer("Xatolik yuz berdi.", show_alert=True)
        return

    _, fmt, short_id = parts
    book = get_cached_book(short_id)

    if not book:
        await callback.answer(
            "⚠️ Ushbu so'rov eskirgan. Iltimos, kitobni qaytadan qidiring.",
            show_alert=True
        )
        return

    await callback.answer("⏳ Kitob tayyorlanmoqda...")
    status_msg = await callback.message.reply(
        f"⏳ <b>{book['title']}</b> ({fmt.upper()}) yuklab olinmoqda, iltimos kuting...",
        parse_mode="HTML"
    )

    temp_file_path = None
    try:
        await callback.bot.send_chat_action(chat_id=callback.message.chat.id, action=ChatAction.UPLOAD_DOCUMENT)
        files = await get_book_available_files(book["identifier"])
        target_file = files.get(fmt)

        # Agar so'ralgan format bo'lmasa, muqobil formatni tekshirish
        if not target_file:
            alt_fmt = "epub" if fmt == "pdf" else "pdf"
            target_file = files.get(alt_fmt)
            if target_file:
                fmt = alt_fmt
            else:
                web_url = book.get("url")
                await status_msg.edit_text(
                    f"❌ Kechirasiz, ushbu kitobning to'g'ridan-to'g'ri fayli topilmadi.\n\n"
                    f"Uni quyidagi havola orqali onlayn o'qishingiz mumkin:\n"
                    f"🔗 <a href='{web_url}'>Kitobni onlayn o'qish</a>",
                    parse_mode="HTML",
                    disable_web_page_preview=True
                )
                return

        file_size_mb = (target_file.get("size") or 0) / (1024 * 1024)
        if file_size_mb > 50:
            await status_msg.edit_text(
                f"⚠️ <b>{book['title']}</b> hajmi {file_size_mb:.1f} MB (Telegram bot limiti 50 MB dan katta).\n\n"
                f"Siz uni quyidagi havola orqali bepul yuklab olishingiz mumkin:\n"
                f"🔗 <a href='{target_file['url']}'>Faylni yuklab olish</a>",
                parse_mode="HTML"
            )
            return

        # Faylni xavfsiz nom bilan vaqtinchalik saqlash
        safe_filename = re.sub(r'[^\w\.\-\(\)]', '_', target_file["name"])
        temp_file_path = os.path.join(DOWNLOAD_DIR, f"{uuid.uuid4().hex[:8]}_{safe_filename}")

        download_res = await download_file_to_disk(target_file["url"], temp_file_path, max_size_mb=50)

        if download_res is None:
            await status_msg.edit_text(
                f"❌ Kitob faylini yuklab olishda xatolik yuz berdi.\n"
                f"Havola orqali to'g'ridan-to'g'ri yuklab ko'rishingiz mumkin:\n"
                f"🔗 <a href='{target_file['url']}'>Fayl havolasi</a>",
                parse_mode="HTML"
            )
            return

        if download_res == -1:
            await status_msg.edit_text(
                f"⚠️ Kitob hajmi juda katta (Telegram 50 MB limiti).\n"
                f"Quyidagi havola orqali to'g'ridan-to'g'ri yuklab oling:\n"
                f"🔗 <a href='{target_file['url']}'>Fayl havolasi</a>",
                parse_mode="HTML"
            )
            return

        doc = FSInputFile(temp_file_path, filename=target_file["name"])
        caption = (
            f"📚 <b>{book['title']}</b>\n"
            f"✍️ Muallif: <i>{book['author']}</i>\n"
            f"📄 Format: {fmt.upper()}\n\n"
            "🤖 @InstaLMX99bot orqali yuklab olindi."
        )

        await callback.message.answer_document(
            document=doc,
            caption=caption,
            parse_mode="HTML"
        )
        await status_msg.delete()

    except Exception as e:
        logger.error(f"Kitobni yuborishda xatolik: {e}")
        await status_msg.edit_text(
            f"❌ Kitobni yuborishda xatolik yuz berdi.",
            parse_mode="HTML"
        )
    finally:
        if temp_file_path and os.path.exists(temp_file_path):
            try:
                os.remove(temp_file_path)
            except OSError:
                pass


# ==================== ILMIY MAQOLALAR (DISSERTATSIYA) BO'LIMI ====================

TYPE_LABELS = {
    "book": "📘 <b>Kitob / darslik / monografiya</b>",
    "book-chapter": "📗 <b>Kitob bobi</b>",
    "reference-entry": "📙 <b>Ma'lumotnoma / lug'at maqolasi</b>",
    "dissertation": "🎓 <b>Dissertatsiya</b>",
}


def format_article(idx: int, a: dict) -> str:
    title = html.escape(a["title"])
    badge = "📗 <b>SCOPUS</b>\n" if a.get("scopus") else ""
    type_label = TYPE_LABELS.get(a.get("type", ""))
    if type_label:
        badge += f"{type_label}\n"
    text = f"{badge}📄 <b>{idx}. {title}</b>\n"
    if a.get("title_uz"):
        text += f"🇺🇿 <b>O'zbekcha nomi:</b> <i>{html.escape(a['title_uz'])}</i>\n"
    text += f"✍️ <i>{html.escape(a['authors'])}</i>\n"
    for code in a.get("paragraphs") or []:
        label = paragraph_label(code)
        if label:
            text += f"📑 <b>Paragraf:</b> {html.escape(label)}\n"
    if a.get("paragraphs") == []:
        text += "📑 <b>Paragraf:</b> <i>umumiy (aniq paragrafga mos kelmadi)</i>\n"
    meta = []
    if a.get("source"):
        meta.append(f"🌐 {html.escape(a['source'])}")
    if a.get("date"):
        meta.append(f"📅 {a['date']}")
    if a.get("journal"):
        meta.append(f"📰 {html.escape(a['journal'][:80])}")
    if a.get("cited_by"):
        meta.append(f"🔁 {a['cited_by']} iqtibos")
    if meta:
        text += " | ".join(meta) + "\n"
    if a.get("topic"):
        text += f"🎯 Mavzu: <i>{html.escape(a['topic'])}</i>\n"
    if a.get("abstract"):
        text += f"\n<blockquote>{html.escape(a['abstract'])}</blockquote>\n"
    text += "\n✅ Ochiq PDF mavjud" if a.get("pdf_url") else "\n🔒 PDF yo'q — manba sahifasida ko'ring"
    return text[:4000]


async def send_articles(bot, chat_id: int, articles: list):
    # Har maqolaga o'zbekcha nom va dissertatsiya paragrafini qo'shish
    for a in articles:
        if "paragraphs" not in a:
            add_paragraphs([a])
    try:
        await add_translations(articles)
    except Exception as e:
        logger.warning(f"Tarjimada xatolik: {e}")
    for idx, a in enumerate(articles, 1):
        short_id = cache_article(a)
        kb = get_article_actions_keyboard(short_id, bool(a.get("pdf_url")), a.get("url"))
        try:
            await bot.send_message(chat_id, format_article(idx, a), reply_markup=kb,
                                   parse_mode="HTML", disable_web_page_preview=True)
        except Exception as e:
            logger.warning(f"Maqolani yuborib bo'lmadi: {e}")


@router.message(Command("maqola"))
@router.message(F.text == "🎓 Ilmiy maqolalar")
async def enter_article_search(message: Message, state: FSMContext):
    await state.set_state(BotStates.article_search)
    topics = get_topics(message.from_user.id)
    topics_text = (
        "\n".join(f"• {html.escape(t)}" for t in topics) if topics
        else "<i>Hali mavzu qo'shilmagan — 🎯 Mavzu qo'shish tugmasini bosing.</i>"
    )
    text = (
        "🎓 <b>Ilmiy maqolalar bo'limi</b>\n\n"
        "🔍 Kalit so'z yoki mavzu yozing — mos maqolalarni topib, ochiq PDF bo'lsa yuklab beraman.\n"
        "🆕 <b>Yangi maqolalar</b> — mavzularingiz bo'yicha so'nggi 2 haftada chiqqan ishlar.\n"
        "📚 <b>So'nggi 10 yil</b> — mavzularingizga eng mos maqolalar, sahifalab.\n"
        "📑 <b>Paragraflar bo'yicha</b> — dissertatsiya rejangizdagi har bir paragrafga oid maqolalar (5 ta manbadan), o'zbekcha nomi bilan.\n"
        "📖 <b>Darslik va qo'llanmalar</b> — ochiq manbalardagi kitob, darslik, monografiya va dissertatsiyalar.\n"
        "🔔 Bot o'zi muntazam tekshiradi va yangi maqola chiqsa sizga yuboradi.\n"
        "📗 <b>Scopus</b> jurnallaridagi maqolalar belgilanadi va birinchi ko'rsatiladi. "
        "<b>Faqat Scopus</b> tugmasi bilan qolganlarini yashirishingiz mumkin.\n\n"
        f"<b>Sizning dissertatsiya mavzularingiz:</b>\n{topics_text}\n\n"
        "💡 <i>Inglizcha kalit so'zlar ko'proq natija beradi, masalan: "
        "<code>Uzbek phraseology</code>, <code>machine learning crop yield</code></i>"
    )
    await message.answer(text, reply_markup=get_article_keyboard(get_scopus_only(message.from_user.id)), parse_mode="HTML")


@router.message(BotStates.article_search, F.text == "🔙 Bosh menyu")
@router.message(BotStates.article_topic, F.text == "🔙 Bosh menyu")
async def exit_article_search(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("🏠 Asosiy menyuga qaytdingiz.", reply_markup=get_main_keyboard())


@router.message(Command("mavzu"))
@router.message(F.text == "🎯 Mavzu qo'shish")
async def ask_topic(message: Message, state: FSMContext, command: Optional[CommandObject] = None):
    if command and command.args:
        await save_topic(message, state, command.args.strip())
        return
    await state.set_state(BotStates.article_topic)
    await message.answer(
        "🎯 <b>Dissertatsiya mavzungizni yoki kalit so'zlarni yozing.</b>\n\n"
        "Bot shu mavzuga yaqin yangi maqolalarni kuzatib boradi.\n"
        "Bir nechta yo'nalish bo'lsa, har birini alohida qo'shing (10 tagacha).\n\n"
        "<i>Masalan: <code>Uzbek folklore phraseological units</code></i>",
        reply_markup=get_article_keyboard(get_scopus_only(message.from_user.id)), parse_mode="HTML"
    )


async def save_topic(message: Message, state: FSMContext, topic: str):
    topic = " ".join(topic.split())[:200]
    if len(topic) < 3:
        await message.answer("⚠️ Mavzu juda qisqa. Qaytadan yozing.")
        return
    added = await add_topic(message.from_user.id, topic)
    await state.set_state(BotStates.article_search)
    if not added:
        await message.answer("⚠️ Bu mavzu allaqachon bor yoki 10 ta limitga yetdingiz.",
                             reply_markup=get_article_keyboard(get_scopus_only(message.from_user.id)))
        return
    await message.answer(
        f"✅ Mavzu qo'shildi: <b>{html.escape(topic)}</b>\n"
        "🔔 Endi shu mavzuda yangi maqola chiqsa, sizga avtomatik yuboraman.\n\n"
        "⏳ <i>So'nggi 2 haftadagi maqolalarni tekshiryapman...</i>",
        reply_markup=get_article_keyboard(get_scopus_only(message.from_user.id)), parse_mode="HTML"
    )
    await show_new_articles(message)


@router.message(BotStates.article_topic, F.text)
async def handle_topic_input(message: Message, state: FSMContext):
    # Mavzu kutilayotganda menyu tugmasi bosilsa — o'sha tugmani bajarish
    if message.text == "🆕 Yangi maqolalar":
        await state.set_state(BotStates.article_search)
        return await show_new_articles(message)
    if message.text == "📋 Mening mavzularim":
        await state.set_state(BotStates.article_search)
        return await list_topics(message)
    if message.text == "🎯 Mavzu qo'shish":
        return
    if message.text == "📑 Paragraflar bo'yicha":
        await state.set_state(BotStates.article_search)
        return await paragraphs_menu(message)
    if message.text == "📖 Darslik va qo'llanmalar":
        await state.set_state(BotStates.article_search)
        return await materials_menu(message)
    if message.text == "📚 So'nggi 10 yil":
        await state.set_state(BotStates.article_search)
        return await decade_menu(message)
    if message.text.startswith("📗 Faqat Scopus"):
        return await toggle_scopus(message, state)
    await save_topic(message, state, message.text)


@router.message(Command("mavzular"))
@router.message(F.text == "📋 Mening mavzularim")
async def list_topics(message: Message):
    topics = get_topics(message.from_user.id)
    if not topics:
        await message.answer("📋 Sizda hali mavzu yo'q. 🎯 <b>Mavzu qo'shish</b> tugmasini bosing.",
                             parse_mode="HTML")
        return
    text = "📋 <b>Kuzatilayotgan mavzular:</b>\n\n" + "\n".join(
        f"{i}. {html.escape(t)}" for i, t in enumerate(topics, 1)
    ) + "\n\n<i>O'chirish uchun pastdagi tugmani bosing:</i>"
    await message.answer(text, reply_markup=get_topics_keyboard(topics), parse_mode="HTML")


@router.callback_query(F.data.startswith("del_topic:"))
async def handle_delete_topic(callback: CallbackQuery):
    try:
        index = int(callback.data.split(":")[1])
    except ValueError:
        await callback.answer("Xatolik", show_alert=True)
        return
    removed = await remove_topic(callback.from_user.id, index)
    if removed is None:
        await callback.answer("Bu mavzu allaqachon o'chirilgan.", show_alert=True)
        return
    await callback.answer("O'chirildi")
    topics = get_topics(callback.from_user.id)
    await callback.message.edit_text(
        f"🗑 O'chirildi: <i>{html.escape(removed)}</i>\n\nQolgan mavzular: {len(topics)} ta",
        reply_markup=get_topics_keyboard(topics) if topics else None, parse_mode="HTML"
    )


DECADE_YEARS = 10
DECADE_PAGE_SIZE = 6


@router.message(Command("dekada"))
@router.message(F.text == "📚 So'nggi 10 yil")
async def decade_menu(message: Message):
    topics = get_topics(message.from_user.id)
    if not topics:
        await message.answer("⚠️ Avval 🎯 <b>Mavzu qo'shish</b> orqali dissertatsiya mavzungizni kiriting.",
                             parse_mode="HTML")
        return
    start_year = date.today().year - DECADE_YEARS
    await message.answer(
        f"📚 <b>So'nggi {DECADE_YEARS} yildagi maqolalar ({start_year}–{date.today().year})</b>\n\n"
        "Mavzuga eng mos maqolalar chiqadi (Scopus maqolalari birinchi).\n"
        "Qaysi yo'nalish bo'yicha ko'rsatay?",
        reply_markup=get_decade_topics_keyboard(topics), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("dek:"))
async def handle_decade(callback: CallbackQuery):
    try:
        _, key, page_s = callback.data.split(":")
        page = max(int(page_s), 1)
    except ValueError:
        await callback.answer("Xatolik", show_alert=True)
        return
    user_id = callback.from_user.id
    topics = get_topics(user_id)
    if key == "a":
        selected = topics
    elif key.isdigit() and int(key) < len(topics):
        selected = [topics[int(key)]]
    else:
        await callback.answer("⚠️ Mavzu topilmadi. Qaytadan tanlang.", show_alert=True)
        return
    if not selected:
        await callback.answer("Mavzular yo'q", show_alert=True)
        return

    await callback.answer("⏳ Qidirilmoqda...")
    await callback.bot.send_chat_action(callback.message.chat.id, ChatAction.TYPING)

    today = date.today()
    from_date = f"{today.year - DECADE_YEARS}-{today.month:02d}-{min(today.day, 28):02d}"
    scopus_only = get_scopus_only(user_id)
    # "Barcha mavzular" tanlansa, har mavzudan ozroq olinadi
    per_topic = DECADE_PAGE_SIZE if len(selected) == 1 else 2
    fetch = 40 if scopus_only else per_topic

    seen_ids, articles = set(), []
    for topic in selected:
        results = await search_articles(topic, limit=fetch, from_date=from_date, page=page)
        if scopus_only:
            results = [a for a in results if a.get("scopus")]
        for a in results[:per_topic]:
            if a["id"] not in seen_ids:
                seen_ids.add(a["id"])
                a["topic"] = topic
                articles.append(a)

    title = "Barcha mavzular" if key == "a" else selected[0]
    if not articles:
        await callback.message.answer(
            f"📭 <b>{html.escape(title)}</b> bo'yicha {'boshqa ' if page > 1 else ''}maqola topilmadi."
            + ("\n📗 <i>Faqat Scopus rejimi yoqiq — uni o'chirib ko'ring.</i>" if scopus_only else ""),
            parse_mode="HTML"
        )
        return

    await callback.message.answer(
        f"📚 <b>{html.escape(title)}</b> — so'nggi {DECADE_YEARS} yil, {page}-sahifa ({len(articles)} ta):",
        parse_mode="HTML"
    )
    await send_articles(callback.bot, callback.message.chat.id, scopus_first(articles))
    await callback.message.answer(
        "Yana maqolalar kerakmi?",
        reply_markup=get_decade_next_keyboard(key, page)
    )


PARAGRAPH_QUERIES_PER_PAGE = 2


@router.message(Command("paragraf"))
@router.message(F.text == "📑 Paragraflar bo'yicha")
async def paragraphs_menu(message: Message):
    await message.answer(
        "📑 <b>Dissertatsiya paragraflari bo'yicha maqolalar</b>\n\n"
        "Paragrafni tanlang — bot unga oid maqolalarni quyidagi manbalardan qidiradi:\n"
        "OpenAlex, Zenodo, arXiv, ACL Anthology, journals.nuu.uz.\n"
        "Har maqolada <b>o'zbekcha nomi</b> va <b>qaysi paragrafga tegishliligi</b> yoziladi.\n\n"
        "<i>Google Scholar, CyberLeninka, eLibrary, ResearchGate va inLibrary.uz uchun "
        "tayyor qidiruv havolalari beriladi.</i>",
        reply_markup=get_paragraphs_keyboard(PARAGRAPHS), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("par:"))
async def handle_paragraph(callback: CallbackQuery):
    try:
        _, code, page_s = callback.data.split(":")
        page = max(int(page_s), 1)
    except ValueError:
        await callback.answer("Xatolik", show_alert=True)
        return
    p = PARAGRAPH_BY_CODE.get(code)
    if not p:
        await callback.answer("Paragraf topilmadi", show_alert=True)
        return

    start = (page - 1) * PARAGRAPH_QUERIES_PER_PAGE
    queries = p["queries"][start:start + PARAGRAPH_QUERIES_PER_PAGE]
    if not queries:
        await callback.answer("Bu paragraf bo'yicha boshqa so'rovlar qolmadi.", show_alert=True)
        return

    await callback.answer("⏳ 5 ta manbadan qidirilmoqda...")
    chat_id = callback.message.chat.id
    await callback.bot.send_chat_action(chat_id, ChatAction.TYPING)
    scopus_only = get_scopus_only(callback.from_user.id)

    articles = await multi_search(queries, per_source=8 if scopus_only else 2)
    if scopus_only:
        articles = [a for a in articles if a.get("scopus")]
    add_paragraphs(articles, default=code)
    # Avval paragraf kalit so'zlariga aniq mos kelganlar, ular ichida Scopus birinchi
    articles.sort(key=lambda a: (not a.get("paragraph_match"), not a.get("scopus")))
    articles = articles[:10]

    header = f"📑 <b>{html.escape(paragraph_label(code))}</b>\n"
    if not articles:
        await callback.message.answer(header + "\n📭 Bu sahifada maqola topilmadi.", parse_mode="HTML")
    else:
        await callback.message.answer(header + f"\n{len(articles)} ta maqola ({page}-sahifa):", parse_mode="HTML")
        await send_articles(callback.bot, chat_id, articles)

    extra = []
    if start + PARAGRAPH_QUERIES_PER_PAGE < len(p["queries"]):
        extra.append([InlineKeyboardButton(text="➡️ Yana ko'rsatish", callback_data=f"par:{code}:{page + 1}")])
    await callback.message.answer(
        "🔎 <b>Shu paragraf bo'yicha boshqa saytlarda:</b>",
        reply_markup=get_manual_links_keyboard(manual_search_links(queries[0]), extra=extra),
        parse_mode="HTML")


MATERIALS_PAGE_SIZE = 6


@router.message(Command("darslik"))
@router.message(F.text == "📖 Darslik va qo'llanmalar")
async def materials_menu(message: Message, command: Optional[CommandObject] = None):
    # /darslik <so'z> — ixtiyoriy so'z bo'yicha to'g'ridan-to'g'ri qidirish
    if command and command.args:
        await send_materials(message.bot, message.chat.id, [command.args.strip()], command.args.strip(), 1)
        return
    topics = get_topics(message.from_user.id)
    if not topics:
        await message.answer(
            "⚠️ Avval 🎯 <b>Mavzu qo'shish</b> orqali mavzungizni kiriting "
            "yoki <code>/darslik kalit so'z</code> deb yozing.", parse_mode="HTML")
        return
    await message.answer(
        "📖 <b>Ochiq manbalardagi darslik, qo'llanma va manbalar</b>\n\n"
        "• 📘 Kitob, darslik va monografiyalar\n"
        "• 📙 Ma'lumotnoma va lug'at maqolalari\n"
        "• 🎓 Dissertatsiyalar\n"
        "• 📚 Archive.org elektron kitoblari (PDF/EPUB)\n\n"
        "Faqat bepul (ochiq) manbalar chiqadi. Qaysi yo'nalish bo'yicha qidiray?\n"
        "<i>Boshqa so'z bilan qidirish: <code>/darslik Old Turkic grammar</code></i>",
        reply_markup=get_decade_topics_keyboard(topics, prefix="mat"), parse_mode="HTML"
    )


async def send_materials(bot, chat_id: int, selected: list, title: str, page: int, key: str = None):
    await bot.send_chat_action(chat_id, ChatAction.TYPING)
    per_topic = MATERIALS_PAGE_SIZE if len(selected) == 1 else 2
    seen_ids, items = set(), []
    for topic in selected:
        for a in await search_materials(topic, limit=per_topic, page=page):
            if a["id"] not in seen_ids:
                seen_ids.add(a["id"])
                a["topic"] = topic
                items.append(a)

    # Archive.org / Open Library dagi elektron kitoblar (faqat 1-sahifada)
    books = []
    if page == 1:
        for topic in selected[:3]:
            try:
                books += await search_books(topic, limit=2 if len(selected) > 1 else 3)
            except Exception as e:
                logger.warning(f"Kitob qidiruvida xatolik: {e}")

    if not items and not books:
        await bot.send_message(
            chat_id, f"📭 <b>{html.escape(title)}</b> bo'yicha {'boshqa ' if page > 1 else ''}ochiq manba topilmadi.\n"
            "💡 Inglizcha yoki ruscha boshqa kalit so'z bilan sinab ko'ring: <code>/darslik ...</code>",
            parse_mode="HTML")
        return

    await bot.send_message(
        chat_id, f"📖 <b>{html.escape(title)}</b> — ochiq manbalar, {page}-sahifa:", parse_mode="HTML")
    if items:
        await send_articles(bot, chat_id, items)
    for b in books:
        year = f" ({b['year']})" if b.get("year") else ""
        kb = get_book_actions_keyboard(short_id=b["short_id"], has_pdf=True, has_epub=True, web_url=b.get("url"))
        await bot.send_message(
            chat_id,
            f"📚 <b>Elektron kitob (Archive.org)</b>\n📖 <b>{html.escape(b['title'])}</b>\n"
            f"✍️ <i>{html.escape(b['author'])}</i>{year}",
            reply_markup=kb, parse_mode="HTML")
    if key is not None and items:
        await bot.send_message(chat_id, "Yana manbalar kerakmi?",
                               reply_markup=get_decade_next_keyboard(key, page, prefix="mat"))


@router.callback_query(F.data.startswith("mat:"))
async def handle_materials(callback: CallbackQuery):
    try:
        _, key, page_s = callback.data.split(":")
        page = max(int(page_s), 1)
    except ValueError:
        await callback.answer("Xatolik", show_alert=True)
        return
    topics = get_topics(callback.from_user.id)
    if key == "a" and topics:
        selected = topics
    elif key.isdigit() and int(key) < len(topics):
        selected = [topics[int(key)]]
    else:
        await callback.answer("⚠️ Mavzu topilmadi. Qaytadan tanlang.", show_alert=True)
        return
    await callback.answer("⏳ Qidirilmoqda...")
    title = "Barcha mavzular" if key == "a" else selected[0]
    await send_materials(callback.bot, callback.message.chat.id, selected, title, page, key=key)


@router.message(Command("scopus"))
@router.message(F.text.in_({"📗 Faqat Scopus: o'chiq", "📗 Faqat Scopus: yoqiq"}))
async def toggle_scopus(message: Message, state: FSMContext):
    new_value = not get_scopus_only(message.from_user.id)
    await set_scopus_only(message.from_user.id, new_value)
    await state.set_state(BotStates.article_search)
    text = (
        "📗 <b>Faqat Scopus rejimi yoqildi.</b>\nQidiruv va yangi maqola xabarlarida faqat Scopus jurnallaridagi maqolalar chiqadi."
        if new_value else
        "📚 <b>Barcha maqolalar rejimi.</b>\nScopus maqolalari belgilanib, ro'yxat boshida turadi."
    )
    await message.answer(text, reply_markup=get_article_keyboard(new_value), parse_mode="HTML")


@router.message(Command("yangi"))
@router.message(F.text == "🆕 Yangi maqolalar")
async def show_new_articles(message: Message):
    user_id = message.from_user.id
    if not get_topics(user_id):
        await message.answer("⚠️ Avval 🎯 <b>Mavzu qo'shish</b> orqali dissertatsiya mavzungizni kiriting.",
                             parse_mode="HTML")
        return
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    articles = await find_new_for_user(user_id, days=14, per_topic=5,
                                       scopus_only=get_scopus_only(user_id))
    if not articles:
        await message.answer(
            "📭 Mavzularingiz bo'yicha so'nggi 2 haftada yangi (hali ko'rsatilmagan) maqola topilmadi.\n"
            "🔔 Yangisi chiqishi bilan o'zim yuboraman.\n\n"
            "💡 <i>Eski maqolalarni ham ko'rish uchun mavzuni oddiy matn qilib yozing.</i>",
            parse_mode="HTML"
        )
        return
    await message.answer(f"🆕 <b>{len(articles)} ta yangi maqola topildi:</b>", parse_mode="HTML")
    await send_articles(message.bot, message.chat.id, articles)


@router.message(BotStates.article_search, F.text)
async def handle_article_query(message: Message):
    query = message.text.strip()
    status = await message.answer(f"🔍 <i>\"{html.escape(query)}\" bo'yicha maqolalar qidirilmoqda...</i>",
                                  parse_mode="HTML")
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    scopus_only = get_scopus_only(message.from_user.id)
    # OpenAlex + Zenodo + arXiv + ACL Anthology + journals.nuu.uz
    articles = await multi_search([query], per_source=20 if scopus_only else 3)
    if scopus_only:
        articles = [a for a in articles if a.get("scopus")]
    articles = scopus_first(articles)[:10]
    links_kb = get_manual_links_keyboard(manual_search_links(query))
    if not articles:
        await status.edit_text(
            f"❌ <b>\"{html.escape(query)}\"</b> bo'yicha maqola topilmadi.\n"
            "💡 Kalit so'zlarni ingliz yoki rus tilida, qisqaroq yozib ko'ring."
            + ("\n📗 <i>Faqat Scopus rejimi yoqiq — uni o'chirib ko'ring.</i>" if scopus_only else ""),
            parse_mode="HTML"
        )
        await message.answer("🔎 Boshqa saytlarda qidirib ko'ring:", reply_markup=links_kb)
        return
    await status.edit_text(f"📚 <b>\"{html.escape(query)}\"</b> bo'yicha {len(articles)} ta maqola "
                           "(OpenAlex, Zenodo, arXiv, ACL Anthology, journals.nuu.uz):",
                           parse_mode="HTML")
    await send_articles(message.bot, message.chat.id, articles)
    await message.answer(
        "🔎 <b>Shu so'rovni boshqa saytlarda ham ko'ring</b>\n"
        "<i>(bu saytlar robotlarni to'sadi, shuning uchun havola orqali ochiladi)</i>",
        reply_markup=links_kb, parse_mode="HTML")


@router.callback_query(F.data.startswith("dl_art:"))
async def handle_article_download(callback: CallbackQuery):
    a = get_cached_article(callback.data.split(":", 1)[1])
    if not a or not a.get("pdf_url"):
        await callback.answer("⚠️ So'rov eskirgan. Maqolani qaytadan qidiring.", show_alert=True)
        return
    await callback.answer("⏳ PDF yuklanmoqda...")
    status = await callback.message.reply("⏳ PDF yuklab olinmoqda...")
    await callback.bot.send_chat_action(callback.message.chat.id, ChatAction.UPLOAD_DOCUMENT)

    safe_title = re.sub(r'[^\w\-]+', '_', a["title"])[:60].strip("_") or "maqola"
    path = os.path.join(DOWNLOAD_DIR, f"{uuid.uuid4().hex[:8]}_{safe_title}.pdf")
    try:
        res = await download_pdf(a["pdf_url"], path)
        if res is None or res == -1:
            reason = "hajmi 50 MB dan katta" if res == -1 else "sayt faylni to'g'ridan-to'g'ri bermadi"
            await status.edit_text(
                f"⚠️ PDF ni Telegramga yuborib bo'lmadi ({reason}).\n"
                f"🔗 <a href='{html.escape(a['pdf_url'])}'>PDF havolasi</a>"
                + (f" | <a href='{html.escape(a['url'])}'>Manba</a>" if a.get("url") else ""),
                parse_mode="HTML", disable_web_page_preview=True
            )
            return
        caption = (
            f"📄 <b>{html.escape(a['title'][:200])}</b>\n"
            f"✍️ <i>{html.escape(a['authors'])}</i>\n"
            f"📅 {a.get('date', '')}" + (f"\n🔗 {a['doi']}" if a.get("doi") else "")
        )[:1024]
        await callback.message.answer_document(FSInputFile(path, filename=f"{safe_title}.pdf"),
                                               caption=caption, parse_mode="HTML")
        await status.delete()
    except Exception as e:
        logger.error(f"Maqola PDF yuborishda xatolik: {e}")
        await status.edit_text("❌ PDF yuborishda xatolik yuz berdi.")
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


async def article_watcher(bot, interval_hours: float = 12):
    """Fon vazifasi: har N soatda obunachilarga yangi maqolalarni yuboradi"""
    await asyncio.sleep(60)  # bot to'liq ishga tushishini kutish
    while True:
        users = all_subscribed_users()
        logger.info(f"Yangi maqolalar tekshirilmoqda: {len(users)} foydalanuvchi")
        for uid in users:
            try:
                articles = await find_new_for_user(uid, days=7, per_topic=3,
                                                   scopus_only=get_scopus_only(uid))
                if articles:
                    await bot.send_message(
                        uid, f"🔔 <b>Dissertatsiya mavzungiz bo'yicha {len(articles)} ta yangi maqola chiqdi!</b>",
                        parse_mode="HTML"
                    )
                    await send_articles(bot, uid, articles)
            except Exception as e:
                logger.warning(f"Foydalanuvchi {uid} uchun yangi maqolalarni yuborib bo'lmadi: {e}")
            await asyncio.sleep(2)
        await asyncio.sleep(interval_hours * 3600)


# ==================== AI SUHBAT BO'LIMI ====================

@router.message(F.text == "🤖 AI Suhbat")
async def enter_ai_chat(message: Message, state: FSMContext):
    await state.set_state(BotStates.ai_chat)
    text = (
        "🤖 <b>AI Suhbat bo'limiga xush kelibsiz!</b>\n\n"
        "Menga istalgan savolingizni berishingiz mumkin:\n"
        "• Maslahat va tavsiyalar\n"
        "• Dasturlash va matematika masalalari\n"
        "• Matnlarni tarjima qilish va tahrirlash\n"
        "• Qiziqarli mavzularda suhbat\n\n"
        "<i>Savolingizni yozib qoldiring:</i>"
    )
    await message.answer(text, reply_markup=get_ai_keyboard(), parse_mode="HTML")


@router.message(BotStates.ai_chat, F.text == "🔙 Bosh menyu")
async def exit_ai_chat(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🏠 Asosiy menyuga qaytdingiz.",
        reply_markup=get_main_keyboard()
    )


@router.message(BotStates.ai_chat, F.text == "🔄 Yangi suhbat")
async def reset_ai_chat(message: Message):
    clear_history(message.from_user.id)
    await message.answer(
        "✅ <b>Suhbat tarixi tozalandi!</b>\nEndi yangi mavzuda savol berishingiz mumkin.",
        reply_markup=get_ai_keyboard(),
        parse_mode="HTML"
    )


# ==================== INSTAGRAM VIDEOLARINI YUKLASH ====================

@router.message(F.text.regexp(INSTAGRAM_REGEX))
async def handle_instagram_link(message: Message):
    match = INSTAGRAM_REGEX.search(message.text)
    if not match:
        return

    url = match.group(1)
    status_msg = await message.answer("⏳ Video yuklab olinmoqda, iltimos kuting...")

    file_path = None
    try:
        await message.bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.UPLOAD_VIDEO)
        result = await download_instagram_video(url)

        if not result or not result.get("file_path"):
            await status_msg.edit_text("❌ Videoni yuklab bo'lmadi. Havolani qayta tekshirib ko'ring.")
            return

        file_path = result["file_path"]
        file_size_mb = os.path.getsize(file_path) / (1024 * 1024)

        if file_size_mb > 50:
            await status_msg.edit_text(
                f"⚠️ Video hajmi juda katta ({file_size_mb:.1f} MB).\n"
                "Telegram botlari orqali faqat 50 MB gacha bo'lgan videolarni jo'natish mumkin."
            )
            return

        video_file = FSInputFile(file_path)
        caption = "✅ <b>Video tayyor!</b>\n\n🤖 @InstaLMX99bot orqali yuklab olindi."

        await message.answer_video(
            video=video_file,
            caption=caption,
            parse_mode="HTML",
            supports_streaming=True
        )
        await status_msg.delete()

    except Exception as e:
        logger.error(f"Xatolik: {e}")
        error_text = (
            "❌ <b>Videoni yuklab olishda xatolik yuz berdi.</b>\n\n"
            "Sabablari:\n"
            "• Profil yopiq (private) bo'lishi mumkin\n"
            "• Video o'chirilgan yoki havola noto'g'ri\n"
            "• Instagram cheklovi yoki internet uzilishi"
        )
        await status_msg.edit_text(error_text, parse_mode="HTML")

    finally:
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError as err:
                logger.warning(f"Faylni o'chirishda xatolik: {err}")


# ==================== AI MATNLI SAVOLLARGA JAVOB BERISH ====================

@router.message(BotStates.ai_chat, F.text)
@router.message(F.text)
async def handle_ai_question(message: Message, state: FSMContext):
    user_id = message.from_user.id
    user_question = message.text.strip()

    if not user_question:
        return

    # Foydalanuvchiga AI yozayotganini ko'rsatish
    await message.bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)

    # AI dan javob olish
    answer = await ask_ai(user_id, user_question)

    # Agar javob juda uzun bo'lsa, qismlarga bo'lib jo'natish
    chunks = chunk_text(answer)
    for chunk in chunks:
        try:
            await message.answer(chunk, parse_mode="Markdown")
        except Exception:
            await message.answer(chunk, parse_mode=None)
