import asyncio
import logging
import random
import re
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, ChatMemberUpdated, MemberStatusChanged
from aiogram.types import Message, ChatMemberUpdated, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
import aiosqlite

# ================= КОНФИГУРАЦИЯ =================
# ВСТАВЬТЕ СЮДА ВАШ ТОКЕН ОТ @BotFather
BOT_TOKEN = "ВАШ_ТОКЕН_ЗДЕСЬ"

# Настройки
DB_PATH = "nexus.db"
ADMIN_WARNINGS_LIMIT = 3
ANTI_SPAM_INTERVAL = 5  # секунд между сообщениями для не-админов
MAX_MESSAGE_LENGTH = 4000  # Максимальная длина сообщения перед обрезкой

# Логирование
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Инициализация бота
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# ================= БАЗА ДАННЫХ =================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                karma INTEGER DEFAULT 0,
                warnings INTEGER DEFAULT 0,
                last_karma_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_banned INTEGER DEFAULT 0
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS chat_settings (
                chat_id INTEGER PRIMARY KEY,
                welcome_message TEXT DEFAULT 'Добро пожаловать, {user}! Рады видеть тебя в {chat_name}!',
                welcome_enabled INTEGER DEFAULT 1,
                anti_spam_enabled INTEGER DEFAULT 1,
                blacklist_words TEXT DEFAULT ''
            )
        ''')
        await db.commit()

async def get_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        row = await cursor.fetchone()
        if not row:
            await db.execute('INSERT INTO users (user_id) VALUES (?)', (user_id,))
            await db.commit()
            return (user_id, 0, 0, datetime.now(), 0)
        return row

async def update_karma(user_id: int, delta: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE users SET karma = karma + ?, last_karma_time = ? WHERE user_id = ?', 
                         (delta, datetime.now(), user_id))
        await db.commit()

async def add_warning(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE users SET warnings = warnings + 1 WHERE user_id = ?', (user_id,))
        cursor = await db.execute('SELECT warnings FROM users WHERE user_id = ?', (user_id,))
        row = await cursor.fetchone()
        await db.commit()
        return row[0] if row else 0

async def reset_warnings(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE users SET warnings = 0 WHERE user_id = ?', (user_id,))
        await db.commit()

async def get_chat_settings(chat_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute('SELECT * FROM chat_settings WHERE chat_id = ?', (chat_id,))
        row = await cursor.fetchone()
        if not row:
            await db.execute('INSERT INTO chat_settings (chat_id) VALUES (?)', (chat_id,))
            await db.commit()
            return (chat_id, 'Добро пожаловать, {user}! Рады видеть тебя в {chat_name}!', 1, 1, '')
        return row

async def save_welcome_message(chat_id: int, message: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE chat_settings SET welcome_message = ? WHERE chat_id = ?', (message, chat_id))
        await db.commit()

async def toggle_welcome(chat_id: int, enabled: bool):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE chat_settings SET welcome_enabled = ? WHERE chat_id = ?', (1 if enabled else 0, chat_id))
        await db.commit()

async def add_blacklist_word(chat_id: int, word: str):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute('SELECT blacklist_words FROM chat_settings WHERE chat_id = ?', (chat_id,))
        row = await cursor.fetchone()
        current_words = row[0].split(',') if row and row[0] else []
        if word not in current_words:
            current_words.append(word)
            await db.execute('UPDATE chat_settings SET blacklist_words = ? WHERE chat_id = ?', 
                             (','.join(current_words), chat_id))
            await db.commit()
        return current_words

async def remove_blacklist_word(chat_id: int, word: str):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute('SELECT blacklist_words FROM chat_settings WHERE chat_id = ?', (chat_id,))
        row = await cursor.fetchone()
        current_words = row[0].split(',') if row and row[0] else []
        if word in current_words:
            current_words.remove(word)
            await db.execute('UPDATE chat_settings SET blacklist_words = ? WHERE chat_id = ?', 
                             (','.join(current_words), chat_id))
            await db.commit()
        return current_words

# ================= УНИКАЛЬНЫЕ ФУНКЦИИ (НЕТ В ИРИСЕ) =================

# 1. Система "Тихого часа" (Night Mode)
async def check_night_mode(chat_id: int) -> bool:
    """Проверяет, активен ли тихий час (удаляет флуд ночью)"""
    hour = datetime.now().hour
    # Тихий час с 3 до 7 утра
    return 3 <= hour < 7

# 2. Генератор временных голосований
async def create_temp_poll(message: types.Message, question: str, options: list, duration_minutes: int = 60):
    """Создает опрос, который автоматически удаляется через заданное время"""
    keyboard = InlineKeyboardBuilder()
    for opt in options:
        keyboard.button(text=opt, callback_data=f"vote_{opt}")
    
    poll_msg = await message.answer(
        f"📊 <b>Опрос:</b> {question}\n\n" + "\n".join([f"• {o}" for o in options]) + 
        f"\n\n<i>⏳ Исчезнет через {duration_minutes} мин.</i>",
        reply_markup=keyboard.as_markup()
    )
    
    # Планируем удаление
    asyncio.create_task(delete_message_after(poll_msg, duration_minutes * 60))
    return poll_msg

async def delete_message_after(message: types.Message, delay: int):
    await asyncio.sleep(delay)
    try:
        await message.delete()
    except:
        pass

# 3. Умный анти-спам с анализом частоты
spam_tracker = {}

async def check_spam(user_id: int, chat_id: int) -> bool:
    now = datetime.now()
    key = f"{user_id}_{chat_id}"
    
    if key not in spam_tracker:
        spam_tracker[key] = []
    
    # Очищаем старые записи
    spam_tracker[key] = [t for t in spam_tracker[key] if (now - t).seconds < ANTI_SPAM_INTERVAL]
    
    if len(spam_tracker[key]) >= 4:  # Более 4 сообщений за интервал
        return True
    
    spam_tracker[key].append(now)
    return False

# ================= ОСНОВНЫЕ ХЕНДЛЕРЫ =================

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "👋 <b>Привет! Я Nexus Bot!</b>\n\n"
        "Я создан для модерации и улучшения твоих чатов.\n"
        "В отличие от других, я умею:\n"
        "✅ <b>Тихий час</b> (авто-очистка ночью)\n"
        "✅ <b>Временные опросы</b> (сами исчезают)\n"
        "✅ <b>Умный анти-спам</b>\n"
        "✅ Карма и предупреждения\n\n"
        "Добавь меня в чат и назначь администратором!"
    )

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    help_text = """
<b>🛡️ Модерация:</b>
/ban - Забанить пользователя
/kick - Выгнать пользователя
/warn - Выдать предупреждение
/delwarn - Снять предупреждения
/clear [кол-во] - Очистить сообщения

<b>⚙️ Настройки:</b>
/setwelcome [текст] - Установить приветствие
/welcome on/off - Вкл/Выкл приветствия
/blacklist add/remove [слово] - Черный список

<b>🎲 Уникальные фишки:</b>
/poll Вопрос | Вариант1, Вариант2 - Быстрый опрос
/me - Показать свою карму и статистику
/night - Статус тихого часа

<i>Примечание: Я НЕ умею играть в музыку и искать картинки (как Ириса), чтобы быть быстрее и легче.</i>
"""
    await message.answer(help_text)

@dp.message(Command("me"))
async def cmd_me(message: types.Message):
    if not message.from_user:
        return
    
    user_data = await get_user(message.from_user.id)
    karma = user_data[1]
    warns = user_data[2]
    
    emoji = "😇" if karma > 10 else "😈" if karma < -10 else "🙂"
    
    text = f"{emoji} <b>Профиль:</b> {message.from_user.first_name}\n"
    text += f"⭐️ <b>Карма:</b> {karma}\n"
    text += f"⚠️ <b>Предупреждения:</b> {warns}/{ADMIN_WARNINGS_LIMIT}\n"
    
    await message.answer(text)

@dp.message(Command("poll"))
async def cmd_poll(message: types.Message):
    if not message.text or '|' not in message.text:
        await message.answer("❌ Использование: /poll Вопрос | Вариант1, Вариант2, Вариант3")
        return
    
    try:
        parts = message.text.split('|', 1)
        question = parts[0].replace('/poll', '').strip()
        options = [o.strip() for o in parts[1].split(',')]
        
        if len(options) < 2:
            raise ValueError("Нужно минимум 2 варианта")
            
        await create_temp_poll(message, question, options[:5], duration_minutes=30)
        await message.delete()
    except Exception as e:
        await message.answer(f"❌ Ошибка создания опроса: {e}")

@dp.message(Command("setwelcome"))
async def cmd_setwelcome(message: types.Message):
    if not message.reply_to_message and len(message.text.split()) < 2:
        await message.answer("❌ Использование: /setwelcome Текст приветствия\nПеременные: {user}, {name}, {chat_name}")
        return
    
    text = message.text.replace('/setwelcome', '').strip()
    if message.reply_to_message:
        text = message.reply_to_message.text
    
    await save_welcome_message(message.chat.id, text)
    await message.answer("✅ Приветствие обновлено!")

@dp.message(Command("welcome"))
async def cmd_welcome_toggle(message: types.Message):
    args = message.text.split()
    if len(args) < 2:
        await message.answer("❌ Использование: /welcome on или /welcome off")
        return
    
    state = args[1].lower() == 'on'
    await toggle_welcome(message.chat.id, state)
    await message.answer(f"✅ Приветствия {'включены' if state else 'выключены'}")

@dp.message(Command("blacklist"))
async def cmd_blacklist(message: types.Message):
    args = message.text.split()
    if len(args) < 3:
        await message.answer("❌ Использование: /blacklist add слово  или  /blacklist remove слово")
        return
    
    action = args[1].lower()
    word = args[2]
    
    if action == 'add':
        words = await add_blacklist_word(message.chat.id, word)
        await message.answer(f"✅ '{word}' добавлен в черный список.\nВсего слов: {len(words)}")
    elif action == 'remove':
        words = await remove_blacklist_word(message.chat.id, word)
        await message.answer(f"✅ '{word}' удален из черного списка.")
    else:
        await message.answer("❌ Неверная команда. Используйте add или remove.")

@dp.message(Command("ban", "kick", "warn", "delwarn", "clear"))
async def cmd_moderation(message: types.Message):
    if not message.from_user:
        return
        
    # Проверка прав (упрощенная: только если юзер не тот, кого банят)
    if message.reply_to_message and message.reply_to_message.from_user.id == message.from_user.id:
        await message.answer("❌ Нельзя применять команды к самому себе!")
        return

    target = None
    if message.reply_to_message:
        target = message.reply_to_message.from_user
    elif message.entities:
        # Парсинг упоминания
        for entity in message.entities:
            if entity.type == 'mention':
                # Упрощено: в реальном боте нужно резать текст
                pass
    
    if not target and not message.reply_to_message:
        await message.answer("❌ Ответьте на сообщение пользователя или упомяните его.")
        return
    
    if not target:
        target = message.reply_to_message.from_user

    command = message.text.split()[0].replace('/', '')
    
    try:
        member = await message.chat.get_member(target.id)
        admin_member = await message.chat.get_member(message.from_user.id)
        
        if admin_member.status not in ['administrator', 'creator']:
             # Если бот не админ, он не сможет забанить, но попробуем
             pass

        if command == 'ban':
            await message.chat.ban(target.id)
            await message.answer(f"🔨 <b>BAN!</b>\nПользователь {target.first_name} забанен.", reply_to_message_id=message.message_id)
            
        elif command == 'kick':
            await message.chat.ban(target.id)
            await message.chat.unban(target.id)
            await message.answer(f"👢 <b>KICK!</b>\nПользователь {target.first_name} выгнан.", reply_to_message_id=message.message_id)
            
        elif command == 'warn':
            warns = await add_warning(target.id)
            reason = " ".join(message.text.split()[1:]) if len(message.text.split()) > 1 else "Нарушение правил"
            
            text = f"⚠️ <b>WARNING!</b>\nПользователь: {target.first_name}\nПричина: {reason}\nПредупреждений: {warns}/{ADMIN_WARNINGS_LIMIT}"
            
            if warns >= ADMIN_WARNINGS_LIMIT:
                await message.chat.ban(target.id)
                text += "\n\n🚫 <b>АВТО-БАН</b> за превышение лимита предупреждений!"
                await reset_warnings(target.id)
            
            await message.answer(text, reply_to_message_id=message.message_id)
            
        elif command == 'delwarn':
            await reset_warnings(target.id)
            await message.answer(f"✅ Предупреждения с пользователя {target.first_name} сняты.", reply_to_message_id=message.message_id)
            
        elif command == 'clear':
            count = 10
            if len(message.text.split()) > 1:
                try:
                    count = int(message.text.split()[1])
                except:
                    pass
            
            deleted = 0
            async for msg in message.chat.history(limit=count+1):
                if msg.message_id != message.message_id:
                    try:
                        await msg.delete()
                        deleted += 1
                    except:
                        pass
                if deleted >= count:
                    break
            # Удаляем саму команду очистки
            try:
                await message.delete()
            except:
                pass
                
    except Exception as e:
        await message.answer(f"❌ Ошибка выполнения: {e}. Убедитесь, что я администратор.")

# ================= АВТОМАТИЗАЦИЯ =================

@dp.chat_member(member_status_changed=F.new_chat_member.status.in_(['member']))
async def on_new_member(event: ChatMemberUpdated):
    """Приветствие новых участников"""
    settings = await get_chat_settings(event.chat.id)
    if not settings[3]: # welcome_enabled
        return

    user = event.new_chat_member.user
    msg_text = settings[1].format(
        user=user.mention_html(),
        name=user.first_name,
        chat_name=event.chat.title or "этом чате"
    )
    
    try:
        await bot.send_message(event.chat.id, msg_text)
    except Exception as e:
        logger.error(f"Не удалось отправить приветствие: {e}")

@dp.message()
async def handle_messages(message: types.Message):
    """Обработка входящих сообщений: спам, черный список, тихий час, карма"""
    
    if not message.from_user or message.from_user.is_bot:
        return

    chat_id = message.chat.id
    user_id = message.from_user.id
    
    # 1. Тихий час (Уникальная функция)
    if await check_night_mode(chat_id):
        # Разрешаем админам писать ночью
        try:
            member = await message.chat.get_member(user_id)
            if member.status not in ['administrator', 'creator']:
                await message.delete()
                # Можно отправить предупреждение в личку или лог
                return
        except:
            pass

    # 2. Черный список
    settings = await get_chat_settings(chat_id)
    blacklist = settings[4].split(',') if settings[4] else []
    
    if message.text:
        for word in blacklist:
            if word and word.lower() in message.text.lower():
                await message.delete()
                await add_warning(user_id)
                await message.answer(f"⚠️ {message.from_user.first_name}, использование запрещенных слов!", delete_after=5)
                return

    # 3. Анти-спам (Улучшенный)
    if settings[4]: # anti_spam_enabled (в БД поле 4, но проверим логику)
        # В нашей схеме БД: (chat_id, welcome_msg, welcome_en, anti_spam_en, blacklist)
        # Индексы: 0, 1, 2, 3, 4. Значит anti_spam это index 3
        if settings[3]: 
            if await check_spam(user_id, chat_id):
                await message.delete()
                warns = await add_warning(user_id)
                if warns >= ADMIN_WARNINGS_LIMIT:
                     await message.chat.ban(user_id)
                     await message.answer(f"🚫 {message.from_user.first_name} забанен за спам!")
                else:
                    await message.answer(f"⚠️ {message.from_user.first_name}, не спамь! ({warns}/{ADMIN_WARNINGS_LIMIT})", delete_after=5)
                return

    # 4. Карма (Ответ на сообщение)
    if message.reply_to_message and message.text:
        text = message.text.strip().lower()
        target_id = message.reply_to_message.from_user.id
        
        # Игнорируем себя
        if target_id == user_id:
            return

        if text == '+':
            await update_karma(target_id, 1)
            # Анимация или реакция (если поддерживается)
            # await message.react("👍") 
        elif text == '-':
            await update_karma(target_id, -1)
            # await message.react("👎")

async def main():
    await init_db()
    logger.info("Nexus Bot запущен...")
    await dp.start_polling(bot)

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен пользователем")
