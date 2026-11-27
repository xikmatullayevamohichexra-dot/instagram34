# 🎓 Dissertatsiya ilmiy maqolalar boti (📚 Kitob Yuklash & 🤖 AI Chat)

Ushbu bot asosiy funksiyalarni birlashtirgan ko'p funksiyali yordamchidir:
1. **🎓 Ilmiy maqolalar**: dissertatsiya paragraflari bo'yicha maqolalar, o'zbekcha nomi bilan (batafsil pastda).
2. **📚 Kitob Yuklash**: Dunyo va o'zbek adabiyoti, darsliklar va ilmiy kitoblarni qidirish, PDF hamda EPUB formatlarida to'g'ridan-to'g'ri Telegram orqali yuklab olish.
3. **🤖 AI Chat (Sun'iy intellekt suhbati)**: Foydalanuvchilarning barcha savollariga (matematika, dasturlash, tarjima, maslahat va h.k.) o'zbek tilida aqlli javob beradi.

---

## 🚀 Asosiy imkoniyatlari
- **Elektron kitoblar qidirish va yuklash (PDF va EPUB)**:
  - Muallif yoki kitob nomi orqali qidirish (o'zbek, rus va ingliz tillarida).
  - Telegram orqali to'g'ridan-to'g'ri PDF yoki EPUB fayl shaklida yuklab olish.
  - Onlayn o'qish havolasi.
- **Aqlli AI Suhbat bo'limi**: Suhbat kontekstini (tarixini) eslab qoladi.
- **Tugmali qulay menyu**:
  - `🤖 AI Suhbat` — Sun'iy intellekt rejimiga o'tish.
  - `📚 Kitob Yuklash` — Kitob qidirish va yuklash rejimiga o'tish.
  - `🎓 Ilmiy maqolalar` — dissertatsiya uchun maqolalar bo'limi.
  - `🔄 Yangi suhbat` — AI xotirasini tozalash.
  - `🔙 Bosh menyu` — Asosiy menyuga qaytish.
- **Render.com / Cloud qo'llab-quvvatlovi**:
  - Web Service sifatida deploy qilish uchun avtomatik health-check server mavjud.
  - Port scan xatosi bo'lmaydi.

---

## 🛠 O'rnatish va Ishga tushirish

### 1-qadam: Tokenni sozlash
[`.env`](file:///.env) faylida bot tokeningiz ko'rsatilgan:
```env
BOT_TOKEN=BotFather_bergan_token
# (Ixtiyoriy) Google Gemini kaliti:
GEMINI_API_KEY=
```

### 2-qadam: Botni ishga tushirish
Papka ichidagi [`run.bat`](file:///run.bat) faylini **ikki marta bosing**.
Yoki terminal orqali:
```powershell
.\venv\Scripts\python.exe main.py
```

---

## 📂 Loyiha tuzilishi
```
bot papka/
│
├── .env                # Bot tokeni
├── config.py           # Sozlamalar
├── ai_service.py       # AI chat xizmati va kontekst boshqaruvi
├── article_service.py  # Ilmiy maqolalar (OpenAlex) va mavzu obunalari
├── book_service.py     # Kitob qidirish va yuklash moduli (Archive.org, OpenLibrary)
├── keyboards.py        # Menyular va inline tugmalar
├── states.py           # FSM holatlari (AI va Kitob qidirish)
├── sources.py          # Zenodo, arXiv, ACL, journals.nuu.uz qidiruvi va o'zbekcha tarjima
├── dissertation_plan.py # Dissertatsiya paragraflari va kalit so'zlari
├── handlers.py         # Bot komandalari va xabar ishlovchilari
├── main.py             # Asosiy ishga tushiruvchi fayl (web server + bot polling)
├── bot.py              # Render/serverlar uchun entrypoint
├── requirements.txt    # Kerakli kutubxonalar
├── run.bat             # 1 marta bosish bilan ishga tushirish
└── README.md           # Qo'llanma
```

---

## 🎓 Ilmiy maqolalar (dissertatsiya uchun)
- `🎓 Ilmiy maqolalar` → kalit so'z yozing: maqolalar, annotatsiya, jurnal, iqtibos soni chiqadi; ochiq PDF bo'lsa **📥 PDF yuklash**.
- `🎯 Mavzu qo'shish` yoki `/mavzu <matn>` — dissertatsiya mavzungizni saqlaydi (10 tagacha).
- Bot har `CHECK_INTERVAL_HOURS` (standart 12) soatda yangi chiqqan maqolalarni tekshirib, **o'zi yuboradi**.
- `/yangi` — hozir tekshirish, `/mavzular` — mavzular ro'yxati va o'chirish.
- 📑 **Paragraflar bo'yicha** (`/paragraf`) — `dissertation_plan.py` dagi 9 ta paragrafning har biri uchun OpenAlex, Zenodo, arXiv, ACL Anthology va journals.nuu.uz'dan maqolalar; har maqolada **o'zbekcha nomi** (MyMemory API) va **tegishli paragraf** ko'rsatiladi. CyberLeninka maqolalari OpenAlex indeksi orqali to'g'ridan-to'g'ri havola/PDF bilan keladi. Har maqola ostida uni Google Scholar, ResearchGate, eLibrary.ru (ruscha nomlar) va inLibrary.uz (o'zbekcha nomlar) da nomi bo'yicha ochadigan tugmalar bor (bu saytlar avtomatik so'rovlarni taqiqlaydi, shuning uchun bot ularga o'zi kirmaydi).
- 📚 **So'nggi 10 yil** (`/dekada`) — mavzularga eng mos maqolalar (10 yil ichida), sahifalab ko'rsatiladi.
- 📖 **Darslik va qo'llanmalar** (`/darslik` yoki `/darslik <so'z>`) — ochiq manbalardagi kitob, darslik, monografiya, ma'lumotnoma, dissertatsiyalar (OpenAlex) va Archive.org elektron kitoblari.
- 📗 **Scopus**: Scopus jurnallaridagi maqolalar belgilanadi va birinchi chiqadi; `📗 Faqat Scopus` tugmasi (yoki `/scopus`) qolganlarini yashiradi. Ro'yxat: `scopus_issn.txt` (Wikidata'dagi Scopus source ID'ga ega jurnallar, ~77 ming ISSN; Scopus'dan chiqarilgan jurnallar ham bo'lishi mumkin).
- Manba: [OpenAlex](https://openalex.org) (250 mln+ ilmiy ish). Ixtiyoriy bepul kalit: `OPENALEX_API_KEY`.

## ☁️ 24/7 ishlatish (Render.com, bepul)
1. Render → **New → Blueprint** → shu GitHub repo (`render.yaml` avtomatik o'qiladi).
2. Environment bo'limida to'ldiring:
   - `BOT_TOKEN` — bot tokeni
   - `OWNER_ID` — sizning Telegram ID raqamingiz (@userinfobot dan oling)
   - `DISSERTATION_TOPICS` — mavzular, `;` bilan ajrating. Masalan: `Uzbek phraseology;cognitive linguistics metaphor`
3. Bot o'zini har 10 daqiqada "ping" qiladi (`RENDER_EXTERNAL_URL`), shuning uchun uxlab qolmaydi.
   Qo'shimcha kafolat uchun [UptimeRobot](https://uptimerobot.com) da `https://<servis>.onrender.com/health` ni 5 daqiqalik monitor qilib qo'ying.

> ⚠️ Bepul Render diskida fayllar qayta ishga tushganda o'chadi. Shuning uchun asosiy mavzularingizni `DISSERTATION_TOPICS` ga yozing — ular har safar tiklanadi.
