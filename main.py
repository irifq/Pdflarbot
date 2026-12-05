import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

TOKEN = "6711555669:AAGjZ9C0j7IlgUtpnX30A5QFilwhwj3r3v8"
CHANNEL_USERNAME = "@pdflar_muhokama"
ADMIN_USERNAMES = ["irifq", "meyaq"]

# =====================================================================
# KITOBLARNI SHU YERGA QO'SHIB BORASIZ (kod ichidagi asosiy baza)
# Botga yangi PDF tashlasangiz, pastda tayyor qator chiqarib beradi,
# shuni nusxalab shu ro'yxat ichiga vergul bilan qo'shib qo'yasiz.
# =====================================================================
INITIAL_BOOKS = [
    # Masalan:
    # {
    #     "id": 1,
    #     "title": "Kitob nomi",
    #     "file_id": "BQACAgIAAxkBA...",
    #     "caption": "📖 <b>Kitob nomi</b>\n\n📥 Bot: @Pdflarbot",
    # },
]

bot = Bot(token=TOKEN)
dp = Dispatcher()

# Xotirada ishlaydigan bazalar (tashqi JSON fayllarsiz)
books_db: list[dict] = [dict(b) for b in INITIAL_BOOKS]
users_db: dict[str, dict] = {}
history_db: dict[str, list[str]] = {}


class AdminBookState(StatesGroup):
    waiting_for_caption = State()


def is_admin_username(username: str | None) -> bool:
    return bool(username and username.lower() in ADMIN_USERNAMES)


def is_admin_message(message: types.Message) -> bool:
    return is_admin_username(message.from_user.username if message.from_user else None)


def is_admin_callback(callback: types.CallbackQuery) -> bool:
    return is_admin_username(callback.from_user.username if callback.from_user else None)


def transliterate(text: str) -> str:
    latin = (
        "sh", "ch", "g'", "o'", "ya", "yu", "ye", "yo",
        "a", "b", "d", "e", "f", "g", "h", "i", "j", "k", "l",
        "m", "n", "o", "p", "q", "r", "s", "t", "u", "v", "x", "y", "z"
    )
    cyrillic = (
        "ш", "ч", "ғ", "ў", "я", "ю", "е", "ё",
        "а", "б", "д", "э", "ф", "г", "ҳ", "и", "ж", "к", "л",
        "м", "н", "о", "п", "қ", "р", "с", "т", "у", "в", "х", "й", "з"
    )
    text_lower = text.lower()
    for l, c in zip(latin, cyrillic):
        text_lower = text_lower.replace(l, c)
    return text_lower


def generate_keywords(title: str) -> list[str]:
    raw_name = title.lower()
    words = [w for w in raw_name.replace("—", " ").replace("-", " ").split() if w]
    cyr_words = [transliterate(w) for w in words]
    lat_cyr_title = transliterate(raw_name)
    return list(set([raw_name, lat_cyr_title] + words + cyr_words))


def rebuild_keywords():
    for book in books_db:
        book["keywords"] = generate_keywords(book.get("title", ""))
        if not book.get("caption"):
            book["caption"] = f"📖 <b>{book.get('title', '')}</b>\n\n📥 Bot: @Pdflarbot"


rebuild_keywords()


async def check_subscription(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_USERNAME, user_id=user_id)
        return member.status in ["creator", "administrator", "member"]
    except Exception:
        return False


# --- VAQTINCHALIK TEXNIK ISHLAR: ADMIN BO'LMAGANLAR UCHUN ---
@dp.message(~F.from_user)
async def unknown_sender_message(message: types.Message):
    await message.answer("<b>⚠️ Bot vaqtincha ishlamayapti.</b>", parse_mode="HTML")


@dp.message(lambda msg: not is_admin_message(msg))
async def maintenance_message(message: types.Message):
    await message.answer("<b>⚠️ Bot vaqtincha ishlamayapti.</b>", parse_mode="HTML")


@dp.callback_query(lambda cb: not is_admin_callback(cb))
async def maintenance_callback(callback: types.CallbackQuery):
    await callback.answer("Bot vaqtincha ishlamayapti.", show_alert=True)


@dp.message(Command("start"))
async def start_handler(message: types.Message):
    user_id = message.from_user.id
    users_db[str(user_id)] = {
        "name": message.from_user.full_name,
        "username": message.from_user.username,
        "id": user_id,
    }

    if not await check_subscription(user_id):
        builder = InlineKeyboardBuilder()
        builder.button(text="📢 Guruhga a'zo bo'lish", url="https://t.me/pdflar_muhokama")
        builder.button(text="✅ Obunani tekshirish", callback_data="check_sub")
        builder.adjust(1)
        text = (
            "<b>✨ Assalomu alaykum!</b>\n\n"
            "Botimizdan to'liq foydalanish uchun oldin quyidagi guruhimizga a'zo bo'ling:\n"
            f"👉 {CHANNEL_USERNAME}\n\n"
            "A'zo bo'lgach, pastdagi <b>«✅ Obunani tekshirish»</b> tugmasini bosing:"
        )
        await message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await show_main_menu(message)


@dp.message(Command("users"))
async def users_list_handler(message: types.Message):
    if not is_admin_message(message):
        return

    if not users_db:
        await message.answer("👥 Hozircha foydalanuvchilar yo'q.")
        return

    text = "👥 <b>Foydalanuvchilar ro'yxati:</b>\n━━━━━━━━━━━━━━━━━━━━━\n\n"
    for i, (uid, udata) in enumerate(users_db.items(), 1):
        name = udata.get("name", "Noma'lum")
        uname = f"@{udata.get('username')}" if udata.get("username") else "Username yo'q"
        text += f"<b>{i}.</b> {name} ({uname}) — <code>ID: {uid}</code>\n"

        if len(text) > 3500:
            await message.answer(text, parse_mode="HTML")
            text = ""

    if text:
        await message.answer(text, parse_mode="HTML")


@dp.message(Command("view"))
async def view_user_history(message: types.Message):
    if not is_admin_message(message):
        return

    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer(
            "⚠️ <b>Xato format!</b>\nIshlatish: <code>/view [raqam]</code> (Masalan: <code>/view 1</code>)",
            parse_mode="HTML",
        )
        return

    index = int(parts[1]) - 1
    user_items = list(users_db.items())

    if index < 0 or index >= len(user_items):
        await message.answer("❌ Bunday raqamli foydalanuvchi topilmadi!")
        return

    uid, udata = user_items[index]
    user_queries = history_db.get(str(uid), [])

    name = udata.get("name", "Noma'lum")
    uname = f"@{udata.get('username')}" if udata.get("username") else "Yo'q"
    profile_link = f"<a href='tg://user?id={uid}'>{name} profili</a>"

    text = (
        f"👤 <b>Foydalanuvchi #{index + 1}:</b> {name} ({uname})\n"
        f"🆔 ID: <code>{uid}</code>\n"
        f"🔗 Profil: {profile_link}\n\n"
        f"💬 <b>Hamma yozganlari tarixi:</b>\n"
    )

    if user_queries:
        for idx, q in enumerate(user_queries, 1):
            text += f"<b>{idx}.</b> {q}\n"
    else:
        text += "<i>Hozircha hech narsa yozmagan.</i>"

    if len(text) > 4000:
        for x in range(0, len(text), 4000):
            await message.answer(text[x:x + 4000], parse_mode="HTML", disable_web_page_preview=True)
    else:
        await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


@dp.message(Command("text"))
async def send_text_to_user(message: types.Message):
    if not is_admin_message(message):
        return

    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        await message.answer(
            "⚠️ <b>Xato format!</b>\nIshlatish: <code>/text [raqam] [xabar]</code>\nMasalan: <code>/text 1 Salom!</code>",
            parse_mode="HTML",
        )
        return

    index = int(parts[1]) - 1
    text_to_send = parts[2]
    user_items = list(users_db.items())

    if index < 0 or index >= len(user_items):
        await message.answer("❌ Bunday raqamli foydalanuvchi topilmadi!")
        return

    uid, udata = user_items[index]
    name = udata.get("name", "Foydalanuvchi")

    try:
        await bot.send_message(
            chat_id=int(uid),
            text=f"💬 <b>Admin xabari:</b>\n\n{text_to_send}",
            parse_mode="HTML",
        )
        profile_link = f"<a href='tg://user?id={uid}'>{name} profili</a>"
        await message.answer(
            f"✅ <b>Xabar muvaffaqiyatli yuborildi!</b>\n\n"
            f"👤 Qabul qiluvchi: {name}\n"
            f"🔗 Profilga kirish: {profile_link}",
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
    except Exception as e:
        await message.answer(f"❌ Xabar yuborib bo'lmadi: {e}")


@dp.message(Command("delete"))
async def delete_book_handler(message: types.Message):
    global books_db
    if not is_admin_message(message):
        return

    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer(
            "⚠️ <b>Xato format!</b>\nIshlatish: <code>/delete [ID]</code> (Masalan: <code>/delete 5</code>)",
            parse_mode="HTML",
        )
        return

    book_id = int(parts[1])
    initial_count = len(books_db)
    books_db = [b for b in books_db if b.get("id") != book_id]

    if len(books_db) < initial_count:
        await message.answer(f"✅ <b>{book_id}-ID</b> raqamli kitob o'chirildi!", parse_mode="HTML")
    else:
        await message.answer(f"❌ <b>{book_id}-ID</b> raqamli kitob topilmadi!", parse_mode="HTML")


@dp.message(Command("stat"))
async def stat_handler(message: types.Message):
    if not is_admin_message(message):
        return

    stat_text = (
        "📊 <b>Bot Statistikasi:</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{len(users_db)}</b> ta\n"
        f"📚 Kitoblar bazasi: <b>{len(books_db)}</b> ta\n\n"
        "📥 Bot: @Pdflarbot"
    )
    await message.answer(stat_text, parse_mode="HTML")


@dp.message(Command("rename"))
async def rename_book_handler(message: types.Message):
    if not is_admin_message(message):
        return

    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        await message.answer(
            "⚠️ <b>Xato format!</b>\nIshlatish tartibi: <code>/rename [ID] [Yangi nom]</code>",
            parse_mode="HTML",
        )
        return

    try:
        book_id = int(parts[1])
        new_title = parts[2].strip()
    except ValueError:
        await message.answer("⚠️ ID raqam faqat sondan iborat bo'lishi kerak!")
        return

    book = next((b for b in books_db if b.get("id") == book_id), None)
    if book:
        book["title"] = new_title
        book["keywords"] = generate_keywords(new_title)
        book["caption"] = f"📖 <b>{new_title}</b>\n\n📥 Bot: @Pdflarbot"
        await message.answer(f"✅ <b>{book_id}-ID</b> dagi kitob nomi o'zgartirildi:\n\n📚 <b>{new_title}</b>", parse_mode="HTML")
    else:
        await message.answer(f"❌ {book_id}-ID raqamli kitob topilmadi!")


@dp.callback_query(F.data == "check_sub")
async def process_check_sub(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if await check_subscription(user_id):
        try:
            await callback.message.delete()
        except Exception:
            pass
        await show_main_menu(callback.message)
    else:
        await callback.answer("❌ Siz hali guruhga a'zo bo'lmadingiz!", show_alert=True)


async def show_main_menu(message: types.Message):
    builder = InlineKeyboardBuilder()
    builder.button(text="🔍 Kitob qidirishni boshlash", callback_data="search_book_prompt")
    text = (
        "<b>✨ Xush kelibsiz!</b>\n\n"
        "Kerakli kitobni topish uchun shunchaki nomini yoki ID raqamini yozib yuboring:"
    )
    await message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@dp.callback_query(F.data == "search_book_prompt")
async def search_prompt(callback: types.CallbackQuery):
    await callback.message.answer("✍️ Marhamat, izlamoqchi bo'lgan kitobingiz nomini yoki ID raqamini yozib yuboring:")
    await callback.answer()


@dp.callback_query(F.data.startswith("get_book_"))
async def send_selected_book(callback: types.CallbackQuery):
    try:
        book_id = int(callback.data.split("_")[2])
    except Exception:
        await callback.answer("❌ Xatolik!", show_alert=True)
        return

    book = next((b for b in books_db if b.get("id") == book_id), None)
    if book:
        await bot.send_document(
            chat_id=callback.message.chat.id,
            document=book["file_id"],
            caption=book.get("caption", f"📖 {book['title']}\n\n📥 Bot: @Pdflarbot"),
            parse_mode="HTML",
        )
        await callback.answer("📂 Kitob yuborildi!")
    else:
        await callback.answer("❌ Kechirasiz, bu kitob topilmadi.", show_alert=True)


@dp.message(F.document)
async def handle_documents(message: types.Message, state: FSMContext):
    if not is_admin_message(message):
        await message.answer("<b>⚠️ Bot vaqtincha ishlamayapti.</b>", parse_mode="HTML")
        return

    document = message.document
    file_name = (document.file_name or "").lower()

    if not file_name.endswith(".pdf"):
        await message.answer("⚠️ Iltimos, faqat PDF formatidagi fayl yuboring!", parse_mode="HTML")
        return

    existing_book = next((b for b in books_db if b.get("file_id") == document.file_id), None)
    if existing_book:
        await message.answer(
            f"⚠️ <b>Bu PDF allaqachon bazada mavjud!</b>\n\nNomi: {existing_book['title']} (ID: {existing_book['id']})",
            parse_mode="HTML",
        )
        return

    await state.update_data(file_id=document.file_id)
    await state.set_state(AdminBookState.waiting_for_caption)
    await message.answer("✍️ <b>Ushbu kitob uchun chiroyli nom (sarlavha) yozib yuboring:</b>", parse_mode="HTML")


@dp.message(AdminBookState.waiting_for_caption, F.text)
async def save_book_with_caption(message: types.Message, state: FSMContext):
    book_title = message.text.strip()
    data = await state.get_data()
    file_id = data.get("file_id")

    if not file_id:
        await message.answer("⚠️ Xatolik yuz berdi. Iltimos, PDF faylni qaytadan tashlang.")
        await state.clear()
        return

    max_id = max([int(b.get("id", 0)) for b in books_db if str(b.get("id", 0)).isdigit()], default=0)
    new_id = max_id + 1

    keywords = generate_keywords(book_title)
    formatted_caption = f"📖 <b>{book_title}</b>\n\n📥 Bot: @Pdflarbot"

    new_book = {
        "id": new_id,
        "title": book_title,
        "keywords": keywords,
        "file_id": file_id,
        "caption": formatted_caption,
    }
    books_db.append(new_book)
    await state.clear()

    code_snippet = (
        f'{{"id": {new_id}, "title": "{book_title}", '
        f'"file_id": "{file_id}", '
        f'"caption": "📖 <b>{book_title}</b>\\n\\n📥 Bot: @Pdflarbot"}},'
    )

    success_text = (
        "✅ <b>Kitob qo'shildi!</b>\n\n"
        f"📚 Nomi: <b>{book_title}</b>\n"
        f"🆔 ID raqami: <b>{new_id}</b>\n"
        f"📊 Jami kitoblar: <b>{len(books_db)} ta</b>\n\n"
        "📋 <b>Kod ichidagi INITIAL_BOOKS ga qo'shish uchun:</b>\n"
        f"<code>{code_snippet}</code>"
    )
    await message.answer(success_text, parse_mode="HTML")


@dp.message(F.text)
async def search_book_handler(message: types.Message):
    user_id = message.from_user.id
    is_admin = is_admin_message(message)

    users_db[str(user_id)] = {
        "name": message.from_user.full_name,
        "username": message.from_user.username,
        "id": user_id,
    }

    user_text = message.text.strip()
    history_db.setdefault(str(user_id), []).append(user_text)

    if not await check_subscription(user_id):
        await start_handler(message)
        return

    query = user_text.lower()
    matched_books = []

    clean_query = query.replace("/id", "").replace("id", "").strip()

    if is_admin and clean_query.isdigit():
        target_id = int(clean_query)
        book = next((b for b in books_db if b.get("id") == target_id), None)
        if book:
            matched_books = [book]
    else:
        query_cyr = transliterate(query)
        for book in books_db:
            title_lower = book.get("title", "").lower()
            title_cyr = transliterate(title_lower)
            if (
                query in title_lower
                or query_cyr in title_cyr
                or any(query in kw or query_cyr in transliterate(kw) for kw in book.get("keywords", []))
            ):
                if book not in matched_books:
                    matched_books.append(book)

    if matched_books:
        response_text = f"📚 <b>Topilgan kitoblar:</b> <code>{len(matched_books)} ta</code>\n━━━━━━━━━━━━━━━━━━━━━\n\n"
        builder = InlineKeyboardBuilder()
        display_books = matched_books[:30]

        for i, book in enumerate(display_books, 1):
            if is_admin:
                response_text += f"<b>{i}.</b> <b>{book['title']}</b>  <code>[ID: {book['id']}]</code>\n"
                btn_text = f"📥 #{book['id']} — {book['title'][:25]}"
            else:
                response_text += f"<b>{i}.</b> <b>{book['title']}</b>\n"
                btn_text = f"📥 {book['title'][:30]}"

            if len(btn_text) > 35:
                btn_text = btn_text[:32] + "..."

            builder.button(text=btn_text, callback_data=f"get_book_{book['id']}")

        if len(matched_books) > 30:
            response_text += f"\n<i>⚠️ Qolgan {len(matched_books) - 30} ta natija ko'rsatilmadi.</i>"

        builder.adjust(1)
        await message.answer(response_text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        not_found_text = (
            "🔍 <b>Hech qanday kitob topilmadi</b>\n\n"
            "<i>Iltimos, qidiruv so'zini o'zgartirib yoki qisqartirib yozib ko'ring.</i>"
        )
        await message.answer(not_found_text, parse_mode="HTML")


async def main():
    logging.basicConfig(level=logging.INFO)
    await bot.get_updates(offset=-1)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
