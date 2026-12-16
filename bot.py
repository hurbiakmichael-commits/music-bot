import os
import asyncio
import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, LabeledPrice, PreCheckoutQuery, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.filters import CommandStart

BOT_TOKEN = os.environ.get("BOT_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
user_credits = {}

def get_credits(user_id: int) -> int:
    if user_id not in user_credits:
        user_credits[user_id] = 3
    return user_credits[user_id]

def get_lang(user) -> str:
    code = (user.language_code or "en").lower()
    if code.startswith("uk"):
        return "uk"
    elif code.startswith("ru"):
        return "ru"
    return "en"

TEXTS = {
    "uk": {
        "start": "👋 Привіт! Я ШІ-бот для пошуку музики.\n\nНапиши мені будь-які слова з пісні, переклад або опис кліпу — і я знайду трек!\n🎁 У тебе є {credits} безкоштовних спроб пошуку.",
        "no_credits": "😔 Твої безкоштовні спроби закінчилися.\nПоповни баланс зірками, щоб продовжити пошук:",
        "buy_btn": "⭐ Купити 10 пошуків за 15 Stars",
        "inv_title": "Пакет: 10 пошуків пісень",
        "inv_desc": "Поповнення балансу на 10 розумних пошуків музики за допомогою ШІ.",
        "inv_label": "10 пошуків",
        "pay_ok": "🎉 Оплата пройшла успішно! Нараховано +10 пошуків.\nТвій поточний баланс: {credits} спроб. Напиши слова пісні!",
        "searching": "🔍 Шукаю трек за твоїм описом...",
        "left": "💡 Залишилося спроб: {credits}",
        "error": "⚠️ Помилка Google API: {err}"
    },
    "ru": {
        "start": "👋 Привет! Я ИИ-бот для поиска музыки.\n\nНапиши мне любые слова из песни, перевод или описание клипа — и я найду трек!\n🎁 У тебя есть {credits} бесплатных попыток поиска.",
        "no_credits": "😔 Твои бесплатные попытки закончились.\nПополни баланс звёздами, чтобы продовжить поиск:",
        "buy_btn": "⭐ Купить 10 поисков за 15 Stars",
        "inv_title": "Пакет: 10 поисков песен",
        "inv_desc": "Пополнение баланса на 10 умных поисков музыки с помощью ИИ.",
        "inv_label": "10 поисков",
        "pay_ok": "🎉 Оплата прошла успешно! Начислено +10 поисков.\nТвой текущий баланс: {credits} попыток. Напиши слова песни!",
        "searching": "🔍 Ищу трек по твоему описанию...",
        "left": "💡 Осталось попыток: {credits}",
        "error": "⚠️ Ошибка Google API: {err}"
    },
    "en": {
        "start": "👋 Hi! I'm an AI music finder bot.\n\nSend me any lyrics, a rough translation, or a description of the song — and I'll find the track!\n🎁 You have {credits} free searches.",
        "no_credits": "😔 You've run out of free searches.\nTop up your balance with Telegram Stars to continue:",
        "buy_btn": "⭐ Buy 10 searches for 15 Stars",
        "inv_title": "Pack: 10 Song Searches",
        "inv_desc": "Top up your balance with 10 AI-powered music searches.",
        "inv_label": "10 searches",
        "pay_ok": "🎉 Payment successful! +10 searches added.\nYour current balance: {credits} searches. Send me some lyrics!",
        "searching": "🔍 Searching for the track...",
        "left": "💡 Searches left: {credits}",
        "error": "⚠️ Google API Error: {err}"
    }
}

@dp.message(CommandStart())
async def cmd_start(message: Message):
    lang = get_lang(message.from_user)
    credits = get_credits(message.from_user.id)
    await message.answer(TEXTS[lang]["start"].format(credits=credits))

@dp.callback_query(F.data == "buy_10")
async def send_stars_invoice(callback: CallbackQuery):
    lang = get_lang(callback.from_user)
    await callback.message.answer_invoice(
        title=TEXTS[lang]["inv_title"],
        description=TEXTS[lang]["inv_desc"],
        payload="pack_10_searches",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=TEXTS[lang]["inv_label"], amount=15)]
    )
    await callback.answer()

@dp.pre_checkout_query()
async def pre_checkout_handler(query: PreCheckoutQuery):
    await query.answer(ok=True)

@dp.message(F.successful_payment)
async def success_payment_handler(message: Message):
    async def ask_gemini(text: str) -> str:
    host = "https://googleapis.com"
    path = "/v1beta/models/gemini-2.0-flash:generateContent"
    url = f"https://{host}{path}?key={GEMINI_API_KEY}"
    user_id = message.from_user.id
    user_credits[user_id] = get_credits(user_id) + 10
    await message.answer(TEXTS[lang]["pay_ok"].format(credits=user_credits[user_id]))

async def ask_gemini(text: str) -> str:
    url = f"https://googleapis.com{GEMINI_API_KEY}"
    prompt = (
        "You are a professional music expert. Find 1 to 3 most likely songs based on partial lyrics, "
        "rough translation, typos, or description. For each song list: 🎵 Title, 🎤 Artist, 📅 Year, and brief reason. "
        "Reply in the EXACT SAME LANGUAGE as the user query. User query: " + text
    )
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload) as resp:
            data = await resp.json()
            if resp.status != 200:
                raise Exception(data.get("error", {}).get("message", str(data)))
            return data["candidates"][0]["content"]["parts"][0]["text"]

@dp.message(F.text)
async def search_music(message: Message):
    lang = get_lang(message.from_user)
    user_id = message.from_user.id
    credits = get_credits(user_id)

    if credits <= 0:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=TEXTS[lang]["buy_btn"], callback_data="buy_10")]
        ])
        await message.answer(TEXTS[lang]["no_credits"], reply_markup=kb)
        return

    wait_msg = await message.answer(TEXTS[lang]["searching"])

    try:
        answer = await ask_gemini(message.text)
        user_credits[user_id] -= 1
        left_text = TEXTS[lang]["left"].format(credits=user_credits[user_id])
        await wait_msg.edit_text(f"{answer}\n\n{left_text}")
    except Exception as e:
        await wait_msg.edit_text(TEXTS[lang]["error"].format(err=str(e)))

async def health_check(request):
    return web.Response(text="Bot is running!")

async def main():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
    
