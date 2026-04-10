import asyncio
import logging
import random
import sqlite3
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

# --- КОНФИГУРАЦИЯ ---
# ВСТАВЬТЕ СЮДА ВАШ ТОКЕН ОТ @BotFather
BOT_TOKEN = "ВАШ_ТОКЕН_ЗДЕСЬ"

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Инициализация бота и диспетчера
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- БАЗА ДАННЫХ ---
def init_db():
    conn = sqlite3.connect('nexus_bot.db')
    cursor = conn.cursor()
    
    # Таблица пользователей
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            karma INTEGER DEFAULT 0,
            warns INTEGER DEFAULT 0,
            banned INTEGER DEFAULT 0,
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Таблица настроек чата
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS chat_settings (
            chat_id INTEGER PRIMARY KEY,
            welcome_enabled INTEGER DEFAULT 1,
            welcome_text TEXT DEFAULT 'Добро пожаловать, {user}!',
            night_mode_enabled INTEGER DEFAULT 0,
            night_start INTEGER DEFAULT 23,
            night_end INTEGER DEFAULT 7
        )
    ''')
    
    # Таблица игр (кликер)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS game_clicker (
            user_id INTEGER PRIMARY KEY,
            score INTEGER DEFAULT 0,
            last_click TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()

init_db()

def get_db():
    return sqlite3.connect('nexus_bot.db')

# --- МАШИНА СОСТОЯНИЙ ДЛЯ ИГР И НАСТРОЕК ---
class GameStates(StatesGroup):
    guess_number = State()
    quiz = State()

class AdminStates(StatesGroup):
    set_welcome = State()

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---
def is_admin(user_id: int, chat_id: int) -> bool:
    """Проверяет, является ли пользователь администратором"""
    try:
        member = asyncio.run(bot.get_chat_member(chat_id, user_id))
        return member.status in ['administrator', 'creator']
    except:
        return False

async def check_admin(message: types.Message) -> bool:
    """Асинхронная проверка админа"""
    member = await bot.get_chat_member(message.chat.id, message.from_user.id)
    return member.status in ['administrator', 'creator']

# --- ОБРАБОТЧИКИ: СИСТЕМНЫЕ ---
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    kb = InlineKeyboardBuilder()
    kb.button(text="🎮 Мини-игры", callback_data="games_menu")
    kb.button(text="📊 Мой профиль", callback_data="my_profile")
    kb.button(text="ℹ️ Помощь", callback_data="help_info")
    
    if message.chat.type == 'private':
        await message.answer(
            f"👋 Привет, {message.from_user.first_name}!\n\n"
            "Я **Nexus Bot** — твой умный помощник для чатов.\n\n"
            "✨ **Что я умею:**\n"
            "• 🛡 Модерация (ответь на сообщение и напиши 'бан')\n"
            "• 🎮 4 Мини-игры (Казино, Кликер, Викторина, Угадай число)\n"
            "• 📊 Аналитика и Карма\n"
            "• 🌙 Тихий час (ночной режим)\n\n"
            "Добавь меня в чат и назначь администратором!",
            reply_markup=kb.as_markup(),
            parse_mode="Markdown"
        )
    else:
        await message.answer("👋 Я здесь! Назначьте меня администратором для полной работы.", reply_markup=kb.as_markup())

@dp.callback_query(F.data == "help_info")
async def cb_help(callback: types.CallbackQuery):
    text = (
        "📘 **Помощь по Nexus Bot**\n\n"
        "**⚡ Быстрые команды админа:**\n"
        "Просто ответьте на сообщение пользователя и напишите:\n"
        "• `бан` или `/ban` — забанить\n"
        "• `кик` или `/kick` — выгнать\n"
        "• `варн` или `/warn` — выдать предупреждение (3 варна = бан)\n"
        "• `тихо` — включить режим тишины на 10 мин\n"
        "• `очистить N` — удалить последние N сообщений\n\n"
        "**🎮 Игры:**\n"
        "• `/casino` — испытать удачу\n"
        "• `/clicker` — игра кликер\n"
        "• `/quiz` — викторина\n"
        "• `/guess` — угадай число\n\n"
        "**📊 Прочее:**\n"
        "• `/me` — мой профиль\n"
        "• `/top` — топ пользователей по карме"
    )
    await callback.message.edit_text(text, parse_mode="Markdown")

# --- ОБРАБОТЧИКИ: МОДЕРАЦИЯ (УМНАЯ) ---
@dp.message()
async def handle_moderation_commands(message: types.Message):
    """Обрабатывает команды модерации через ответ на сообщение"""
    if message.reply_to_message and message.chat.type != 'private':
        text = message.text.lower().strip() if message.text else ""
        
        # Проверка на админа
        if not await check_admin(message):
            return

        target_user = message.reply_to_message.from_user
        target_id = target_user.id
        
        # Бан
        if text in ['бан', 'ban', '/ban']:
            try:
                await bot.ban_chat_member(message.chat.id, target_id)
                await message.reply(f"🔨 Пользователь {target_user.mention_html()} забанен.", parse_mode="HTML")
                # Удаляем сообщение админа и забаненного
                await message.delete()
                await message.reply_to_message.delete()
            except Exception as e:
                await message.reply(f"Ошибка бана: {e}")
        
        # Кик
        elif text in ['кик', 'kick', '/kick']:
            try:
                await bot.kick_chat_member(message.chat.id, target_id, until_date=datetime.now() + timedelta(seconds=5))
                await message.reply(f"👢 Пользователь {target_user.mention_html()} кикнут.", parse_mode="HTML")
                await message.delete()
            except Exception as e:
                await message.reply(f"Ошибка кика: {e}")

        # Варн
        elif text in ['варн', 'warn', '/warn']:
            conn = get_db()
            cur = conn.cursor()
            cur.execute("SELECT warns FROM users WHERE user_id = ?", (target_id,))
            row = cur.fetchone()
            warns = row[0] + 1 if row else 1
            
            cur.execute("INSERT OR REPLACE INTO users (user_id, warns) VALUES (?, ?)", (target_id, warns))
            conn.commit()
            conn.close()
            
            await message.reply(f"⚠️ Предупреждение выдано! ({warns}/3)")
            
            if warns >= 3:
                await bot.ban_chat_member(message.chat.id, target_id)
                await message.reply(f"🔨 Пользователь забанен автоматически после 3 предупреждений.")
        
        # Очистка сообщений (очистить 5)
        elif text.startswith('очистить') or text.startswith('delete'):
            parts = text.split()
            count = int(parts[1]) if len(parts) > 1 else 5
            count = min(count, 100) # Лимит телеграма
            
            deleted = 0
            async for msg in bot.get_messages(message.chat.id, offset=message.message_id, limit=count+1):
                try:
                    await msg.delete()
                    deleted += 1
                except:
                    pass
            # Удаляем саму команду
            try:
                await message.delete()
            except:
                pass

# --- ОБРАБОТЧИКИ: ПРИВЕТСТВИЯ ---
@dp.message(F.new_chat_members)
async def on_new_member(message: types.Message):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT welcome_enabled, welcome_text FROM chat_settings WHERE chat_id = ?", (message.chat.id,))
    row = cur.fetchone()
    
    if row and row[0]:
        text = row[1]
        for user in message.new_chat_members:
            user_text = text.replace("{user}", user.mention_html()).replace("{name}", user.first_name)
            
            kb = InlineKeyboardBuilder()
            kb.button(text="✅ Я прочитал правила", callback_data=f"verify_{user.id}")
            
            await message.answer(user_text, parse_mode="HTML", reply_markup=kb.as_markup())
    
    # Регистрация в БД
    for user in message.new_chat_members:
        cur.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (user.id, user.username))
    conn.commit()
    conn.close()

@dp.callback_query(F.data.startswith("verify_"))
async def cb_verify(callback: types.CallbackQuery):
    user_id = int(callback.data.split("_")[1])
    if callback.from_user.id == user_id:
        await callback.answer("✅ Верификация пройдена!", show_alert=True)
        # Тут можно добавить логику размутинга если бот мутит новичков
    else:
        await callback.answer("❌ Это не ваша кнопка!", show_alert=True)

# --- МИНИ-ИГРЫ ---

# 1. Казино
@dp.message(Command("casino"))
async def cmd_casino(message: types.Message):
    kb = InlineKeyboardBuilder()
    kb.button(text="🎰 Крутить (100 кармы)", callback_data="casino_spin")
    kb.button(text="❌ Закрыть", callback_data="close_game")
    
    await message.answer(
        "🎰 **Казино Nexus**\n\n"
        "Испытай удачу! Стоимость вращения: 100 кармы.\n"
        "Выигрыш: x2, x3, x5 или джекпот!",
        reply_markup=kb.as_markup(),
        parse_mode="Markdown"
    )

@dp.callback_query(F.data == "casino_spin")
async def cb_casino_spin(callback: types.CallbackQuery):
    conn = get_db()
    cur = conn.cursor()
    
    user_id = callback.from_user.id
    cur.execute("SELECT karma FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    karma = row[0] if row else 0
    
    if karma < 100:
        await callback.answer("❌ Недостаточно кармы! Нужно 100.", show_alert=True)
        return
    
    # Списываем карму
    cur.execute("UPDATE users SET karma = karma - 100 WHERE user_id = ?", (user_id,))
    
    # Логика игры
    rand = random.randint(1, 100)
    win_msg = ""
    win_amount = 0
    
    if rand > 95: # Джекпот 5%
        win_amount = 500
        win_msg = "🎉 ДЖЕКПОТ! +500 кармы!"
    elif rand > 80: # x3 15%
        win_amount = 300
        win_msg = "🔥 Супер! +300 кармы!"
    elif rand > 60: # x2 20%
        win_amount = 200
        win_msg = "✅ Победа! +200 кармы!"
    else: # Проигрыш 60%
        win_msg = "😔 Не повезло... Попробуй еще раз."
    
    if win_amount > 0:
        cur.execute("UPDATE users SET karma = karma + ? WHERE user_id = ?", (win_amount, user_id))
    
    conn.commit()
    conn.close()
    
    await callback.message.edit_text(f"🎰 Результат:\n{win_msg}\n\nБаланс изменен.", reply_markup=None)

# 2. Кликер
@dp.message(Command("clicker"))
async def cmd_clicker(message: types.Message):
    kb = InlineKeyboardBuilder()
    kb.button(text="👆 КЛИК!", callback_data="click_action")
    kb.button(text="📊 Статистика", callback_data="click_stats")
    
    await message.answer("👆 **Кликер**\nНажимай кнопку и зарабатывай очки!", reply_markup=kb.as_markup(), parse_mode="Markdown")

@dp.callback_query(F.data == "click_action")
async def cb_click_action(callback: types.CallbackQuery):
    conn = get_db()
    cur = conn.cursor()
    user_id = callback.from_user.id
    
    cur.execute("SELECT score FROM game_clicker WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    score = row[0] + 1 if row else 1
    
    cur.execute("INSERT OR REPLACE INTO game_clicker (user_id, score, last_click) VALUES (?, ?, ?)", 
                (user_id, score, datetime.now()))
    conn.commit()
    conn.close()
    
    await callback.answer(f"+1 очко! Всего: {score}", show_alert=False)
    
    # Обновляем клавиатуру со счетом
    kb = InlineKeyboardBuilder()
    kb.button(text=f"👆 КЛИК! ({score})", callback_data="click_action")
    kb.button(text="📊 Статистика", callback_data="click_stats")
    await callback.message.edit_reply_markup(reply_markup=kb.as_markup())

@dp.callback_query(F.data == "click_stats")
async def cb_click_stats(callback: types.CallbackQuery):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT user_id, score FROM game_clicker ORDER BY score DESC LIMIT 5")
    rows = cur.fetchall()
    conn.close()
    
    text = "🏆 **Топ кликеров:**\n"
    for i, (uid, score) in enumerate(rows, 1):
        text += f"{i}. User ID {uid}: {score} очков\n"
    
    await callback.message.answer(text, parse_mode="Markdown")

# 3. Угадай число
@dp.message(Command("guess"))
async def cmd_guess(message: types.Message, state: FSMContext):
    number = random.randint(1, 10)
    await state.update_data(secret_number=number)
    await state.set_state(GameStates.guess_number)
    
    await message.answer("🤔 Я загадал число от 1 до 10. Попробуй угадать! (Отправь число)")

@dp.message(GameStates.guess_number)
async def process_guess(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Пожалуйста, отправь число!")
        return
    
    data = await state.get_data()
    secret = data.get("secret_number")
    user_num = int(message.text)
    
    if user_num == secret:
        await message.answer("🎉 ПОБЕДА! Ты угадал число!")
        # Начислим карму за победу
        conn = get_db()
        cur = conn.cursor()
        cur.execute("UPDATE users SET karma = karma + 50 WHERE user_id = ?", (message.from_user.id,))
        conn.commit()
        conn.close()
    else:
        await message.answer(f"❌ Мимо! Было загадано число {secret}. Попробуй еще раз командой /guess")
    
    await state.clear()

# 4. Викторина (простая)
@dp.message(Command("quiz"))
async def cmd_quiz(message: types.Message):
    questions = [
        {"q": "Столица Франции?", "a": ["Париж", "Лондон", "Берлин"], "correct": 0},
        {"q": "Сколько планет в Солнечной системе?", "a": ["7", "8", "9"], "correct": 1},
        {"q": "Химическая формула воды?", "a": ["CO2", "H2O", "O2"], "correct": 1},
    ]
    
    q = random.choice(questions)
    
    kb = InlineKeyboardBuilder()
    for i, ans in enumerate(q["a"]):
        kb.button(text=ans, callback_data=f"quiz_ans_{i}_{q['correct']}")
    
    await message.answer(f"❓ Вопрос: {q['q']}", reply_markup=kb.as_markup())

@dp.callback_query(F.data.startswith("quiz_ans_"))
async def cb_quiz_ans(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    selected = int(parts[2])
    correct = int(parts[3])
    
    if selected == correct:
        await callback.answer("✅ Верно! +10 кармы", show_alert=True)
        conn = get_db()
        cur = conn.cursor()
        cur.execute("UPDATE users SET karma = karma + 10 WHERE user_id = ?", (callback.from_user.id,))
        conn.commit()
        conn.close()
    else:
        await callback.answer("❌ Неверно!", show_alert=True)
    
    await callback.message.delete()

# --- ПРОФИЛЬ И КАРМА ---
@dp.message(Command("me"))
async def cmd_me(message: types.Message):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT karma, warns FROM users WHERE user_id = ?", (message.from_user.id,))
    row = cur.fetchone()
    
    if row:
        karma, warns = row
    else:
        karma, warns = 0, 0
    
    text = (
        f"👤 **Профиль:** {message.from_user.first_name}\n"
        f"💎 **Карма:** {karma}\n"
        f"⚠️ **Предупреждения:** {warns}/3\n"
        f"📅 **В чате с:** сегодня" # Можно улучшить дату
    )
    await message.answer(text, parse_mode="Markdown")

@dp.message(Command("top"))
async def cmd_top(message: types.Message):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT user_id, karma FROM users ORDER BY karma DESC LIMIT 10")
    rows = cur.fetchall()
    conn.close()
    
    text = "🏆 **Топ пользователей по карме:**\n"
    for i, (uid, k) in enumerate(rows, 1):
        # Попытка получить имя (если бот помнит или просто по ид)
        text += f"{i}. ID {uid}: {k} 💎\n"
    
    await message.answer(text)

# --- ЗАПУСК ---
async def main():
    await dp.start_polling(bot)

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот остановлен")
