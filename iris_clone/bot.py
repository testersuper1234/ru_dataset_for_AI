import asyncio
import logging
import random
import re
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandStart, ChatMemberUpdatedFilter
from aiogram.types import Message, ChatMemberOwner, ChatMemberAdministrator
from aiogram.utils.markdown import hbold, hlink
from aiohttp import ClientSession

# ================= КОНФИГУРАЦИЯ =================
# Вставьте сюда токен от @BotFather
BOT_TOKEN = "ВАШ_ТОКЕН_ЗДЕСЬ"

# Настройки
ADMIN_IDS = []  # Список ID администраторов (можно оставить пустым, тогда только создатель)
WELCOME_MESSAGE = "Добро пожаловать, {user}! 🎉\nНапишите /help для списка команд."
GOODBYE_MESSAGE = "{user} покинул чат. 👋"
SPAM_KEYWORDS = ["казино", "крипта", "инвестиции", "заработок", "схема"]  # Пример анти-спама

# ================= ЛОГИРОВАНИЕ =================
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# ================= ИНИЦИАЛИЗАЦИЯ =================
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ================= БАЗА ДАННЫХ (В ПАМЯТИ) =================
# Для простоты храним данные в памяти. Для продакшена лучше использовать SQLite/PostgreSQL
user_karma = {}  # karma: {chat_id: {user_id: value}}
warnings = {}    # warnings: {chat_id: {user_id: count}}

# ================= ХЕЛПЕРЫ =================
def is_admin(user_id: int, chat_members: list = None):
    # Простая проверка, в реальном боте нужно получать статус через get_chat_member
    return user_id in ADMIN_IDS

async def get_user_status(chat_id: int, user_id: int):
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ['administrator', 'creator']
    except:
        return False

# ================= КОМАНДЫ АДМИНИСТРИРОВАНИЯ =================

@dp.message(Command("ban"))
async def cmd_ban(message: Message):
    if not await get_user_status(message.chat.id, message.from_user.id):
        return await message.reply("❌ У вас нет прав.")
    
    if message.reply_to_message:
        user_id = message.reply_to_message.from_user.id
        user_name = message.reply_to_message.from_user.full_name
    elif len(message.text.split()) > 1:
        # Попытка найти по юзернейму или ID (упрощенно)
        arg = message.text.split()[1]
        if arg.isdigit():
            user_id = int(arg)
            user_name = arg
        else:
            return await message.reply("Укажите ID или ответьте на сообщение пользователя.")
    else:
        return await message.reply("Ответьте на сообщение пользователя или укажите его ID.")

    try:
        await message.chat.ban(user_id)
        await message.reply(f"🔨 Пользователь {hlink(user_name, f'tg://user?id={user_id}')} забанен.")
        # Разбан через секунду, если нужно просто кикнуть (опционально)
        # asyncio.create_task(unban_later(message.chat.id, user_id))
    except Exception as e:
        await message.reply(f"Ошибка бана: {e}")

@dp.message(Command("kick"))
async def cmd_kick(message: Message):
    if not await get_user_status(message.chat.id, message.from_user.id):
        return await message.reply("❌ У вас нет прав.")
    
    if not message.reply_to_message:
        return await message.reply("Ответьте на сообщение пользователя.")
    
    user_id = message.reply_to_message.from_user.id
    user_name = message.reply_to_message.from_user.full_name
    
    try:
        await message.chat.ban(user_id)
        await message.chat.unban(user_id)
        await message.reply(f"👢 Пользователь {hlink(user_name, f'tg://user?id={user_id}')} кикнут.")
    except Exception as e:
        await message.reply(f"Ошибка кика: {e}")

@dp.message(Command("warn"))
async def cmd_warn(message: Message):
    if not await get_user_status(message.chat.id, message.from_user.id):
        return await message.reply("❌ У вас нет прав.")
    
    if not message.reply_to_message:
        return await message.reply("Ответьте на сообщение пользователя.")
    
    user_id = message.reply_to_message.from_user.id
    chat_id = message.chat.id
    
    if chat_id not in warnings:
        warnings[chat_id] = {}
    if user_id not in warnings[chat_id]:
        warnings[chat_id][user_id] = 0
        
    warnings[chat_id][user_id] += 1
    count = warnings[chat_id][user_id]
    
    if count >= 3:
        await message.chat.ban(user_id)
        await message.reply(f"⚠️ Пользователь получил 3 предупреждения и был забанен.")
        warnings[chat_id][user_id] = 0
    else:
        await message.reply(f"⚠️ Предупреждение! ({count}/3)")

@dp.message(Command("clear"))
async def cmd_clear(message: Message):
    if not await get_user_status(message.chat.id, message.from_user.id):
        return await message.reply("❌ У вас нет прав.")
    
    try:
        count = int(message.text.split()[1]) if len(message.text.split()) > 1 else 10
        count = min(count, 100)  # Ограничение API Telegram
        deleted = await message.chat.delete_messages(range(message.message_id - count, message.message_id))
        await message.reply(f"🧹 Удалено {len(deleted)} сообщений.", delete_after=5)
    except Exception as e:
        await message.reply(f"Ошибка очистки: {e}")

# ================= ПОЛЕЗНЫЕ ФУНКЦИИ (НОВЫЕ) =================

@dp.message(Command("karma"))
async def cmd_karma(message: Message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    
    if chat_id not in user_karma:
        user_karma[chat_id] = {}
    
    if user_id not in user_karma[chat_id]:
        user_karma[chat_id][user_id] = 0
        
    karma = user_karma[chat_id][user_id]
    await message.reply(f"⭐ Ваша карма: {karma}")

@dp.message(F.text.regexp(r'^[\+\-]$'))
async def karma_change(message: Message):
    if not message.reply_to_message:
        return
    
    target_user = message.reply_to_message.from_user.id
    author_user = message.from_user.id
    
    if target_user == author_user:
        return await message.reply("Нельзя менять карму самому себе!", delete_after=5)
    
    chat_id = message.chat.id
    if chat_id not in user_karma:
        user_karma[chat_id] = {}
        
    if target_user not in user_karma[chat_id]:
        user_karma[chat_id][target_user] = 0
    
    if message.text == '+':
        user_karma[chat_id][target_user] += 1
        await message.reply("➕ Карма увеличена!")
    elif message.text == '-':
        user_karma[chat_id][target_user] -= 1
        await message.reply("➖ Карма уменьшена!")

@dp.message(Command("weather"))
async def cmd_weather(message: Message):
    if len(message.text.split()) < 2:
        return await message.reply("Использование: /weather <город>")
    
    city = " ".join(message.text.split()[1:])
    await message.reply(f"🌤 Погода в городе {city}...\n(Для реальной погоды нужно подключить API OpenWeatherMap)")
    # Здесь можно добавить реальный запрос к API через aiohttp

@dp.message(Command("quote"))
async def cmd_quote(message: Message):
    quotes = [
        "«Программирование — это искусство говорить другому человеку, что ты хочешь, чтобы компьютер сделал.» — Дон Кнут",
        "«Прежде чем писать код, напишите тест.»",
        "«Хороший код сам себя документирует.»",
        "«Сначала заставь это работать, потом заставь это работать правильно.»"
    ]
    await message.reply(random.choice(quotes))

@dp.message(Command("ping"))
async def cmd_ping(message: Message):
    start = datetime.now()
    msg = await message.reply("🏓 Понг!")
    end = datetime.now()
    latency = (end - start).total_seconds() * 1000
    await msg.edit_text(f"🏓 Понг! Задержка: {latency:.2f}мс")

# ================= ПРИВЕТСТВИЯ И ПРОЩАНИЯ =================

@dp.chat_member(ChatMemberUpdatedFilter(from_status=~F.chat_member.is_member(), to_status=F.chat_member.is_member()))
async def welcome_handler(event: ChatMemberUpdated):
    user = event.new_chat_member.user
    await event.answer(f"Добро пожаловать, {user.full_name}! 🎉", show_alert=False)
    # Можно отправить сообщение в чат, если бот имеет права
    try:
        await bot.send_message(event.chat.id, WELCOME_MESSAGE.format(user=hlink(user.first_name, f'tg://user?id={user.id}')))
    except:
        pass

@dp.chat_member(ChatMemberUpdatedFilter(from_status=F.chat_member.is_member(), to_status=~F.chat_member.is_member()))
async def goodbye_handler(event: ChatMemberUpdated):
    user = event.old_chat_member.user
    try:
        await bot.send_message(event.chat.id, GOODBYE_MESSAGE.format(user=hlink(user.first_name, f'tg://user?id={user.id}')))
    except:
        pass

# ================= АНТИ-СПАМ =================

@dp.message()
async def anti_spam(message: Message):
    if not message.text:
        return
    
    text_lower = message.text.lower()
    for keyword in SPAM_KEYWORDS:
        if keyword in text_lower:
            if not await get_user_status(message.chat.id, message.from_user.id):
                await message.delete()
                await message.answer(f"⚠️ Сообщение удалено: обнаружен спам («{keyword}»).", delete_after=5)
            break

# ================= СТАРТ И ПОМОЩЬ =================

@dp.message(CommandStart())
async def cmd_start(message: Message):
    await message.reply(
        "👋 Привет! Я ваш новый модератор и помощник.\n"
        "Добавьте меня в чат и назначьте администратором для полной работы."
    )

@dp.message(Command("help"))
async def cmd_help(message: Message):
    help_text = (
        "🛠 **Список команд:**\n\n"
        "👮 **Модерация:**\n"
        "/ban - Забанить пользователя (ответом или по ID)\n"
        "/kick - Выгнать пользователя\n"
        "/warn - Выдать предупреждение (3 = бан)\n"
        "/clear <кол-во> - Очистить сообщения\n\n"
        "🎲 **Развлечения и утилиты:**\n"
        "/karma - Проверить карму\n"
        "+ / - (ответом) - Изменить карму\n"
        "/quote - Случайная цитата\n"
        "/weather <город> - Погода (заглушка)\n"
        "/ping - Проверка задержки бота\n\n"
        "🔒 **Администрирование:**\n"
        "Авто-приветствие и анти-спам включены по умолчанию."
    )
    await message.reply(help_text)

# ================= ЗАПУСК =================

async def main():
    logger.info("Бот запускается...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен.")
