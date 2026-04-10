import asyncio
import logging
import random
import sqlite3
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice, PreCheckoutQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

# --- КОНФИГУРАЦИЯ ---
# Вставьте сюда токен от @BotFather
BOT_TOKEN = "ВАШ_ТОКЕН_ЗДЕСЬ"
# ID владельца бота (ваш числовой ID), чтобы видеть логи донатов
ADMIN_ID = 0 

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Инициализация бота и диспетчера
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# --- БАЗА ДАННЫХ ---
def init_db():
    conn = sqlite3.connect('nexus.db')
    c = conn.cursor()
    # Пользователи
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        balance INTEGER DEFAULT 1000,
        xp INTEGER DEFAULT 0,
        level INTEGER DEFAULT 1,
        mining_speed REAL DEFAULT 1.0,
        last_mine TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    # История игр
    c.execute('''CREATE TABLE IF NOT EXISTS game_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        game_type TEXT,
        result TEXT,
        amount INTEGER,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.commit()
    conn.close()

init_db()

def get_user(user_id):
    conn = sqlite3.connect('nexus.db')
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    if not row:
        c.execute("INSERT INTO users (user_id) VALUES (?)", (user_id,))
        conn.commit()
        row = (user_id, 1000, 0, 1, 1.0, datetime.now())
    conn.close()
    return {
        "user_id": row[0],
        "balance": row[1],
        "xp": row[2],
        "level": row[3],
        "mining_speed": row[4],
        "last_mine": row[5]
    }

def update_balance(user_id, amount):
    conn = sqlite3.connect('nexus.db')
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

def add_xp(user_id, amount):
    conn = sqlite3.connect('nexus.db')
    c = conn.cursor()
    c.execute("UPDATE users SET xp = xp + ? WHERE user_id = ?", (amount, user_id))
    # Проверка уровня
    c.execute("SELECT xp, level FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    if row:
        new_xp, lvl = row
        req_xp = lvl * 100
        if new_xp >= req_xp:
            c.execute("UPDATE users SET level = level + 1, xp = 0 WHERE user_id = ?", (user_id,))
            conn.commit()
            return True # Level up
    conn.commit()
    conn.close()
    return False

# --- МАШИНА СОСТОЯНИЙ ДЛЯ ИГР ---
class GameStates(StatesGroup):
    guess_number = State()
    bet_casino = State()
    bet_mining = State()

# --- КЛАВИАТУРЫ ---
def get_main_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="🎰 Казино", callback_data="game_casino")
    builder.button(text="🔢 Угадай число", callback_data="game_guess")
    builder.button(text="⛏️ Майнинг", callback_data="game_mining")
    builder.button(text="💎 Донат (Stars)", callback_data="donate_stars")
    builder.button(text="👤 Профиль", callback_data="profile")
    builder.adjust(2, 2, 1)
    return builder.as_markup()

def get_casino_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="🍒 777 (x3)", callback_data="casino_777")
    builder.button(text="🎲 Орел/Решка (x2)", callback_data="casino_coin")
    builder.button(text="🔙 Меню", callback_data="menu")
    builder.adjust(1, 1)
    return builder.as_markup()

# --- МОДЕРАЦИЯ (БЕЗ СЛЭШЕЙ) ---
@dp.message(F.text.lower().in_(["бан", "ban", "кик", "kick", "мут", "mute", "варн", "warn"]))
async def smart_moderation(message: types.Message):
    if not message.reply_to_message:
        return # Игнорировать если не ответ
    
    # Проверка прав админа (упрощенная, в продакшене лучше проверять через get_chat_member)
    chat_member = await message.chat.get_member(message.from_user.id)
    if chat_member.status not in ['administrator', 'creator']:
        return

    target = message.reply_to_message.from_user
    action = message.text.lower()
    
    try:
        if action in ["бан", "ban"]:
            await message.chat.ban_member(target.id)
            await message.answer(f"🔨 {target.full_name} забанен.", reply_to_message_id=message.message_id)
        elif action in ["кик", "kick"]:
            await message.chat.kick_member(target.id)
            await message.chat.unban_member(target.id)
            await message.answer(f"👢 {target.full_name} кикнут.", reply_to_message_id=message.message_id)
        elif action in ["мут", "mute"]:
            await message.chat.restrict_member(target.id, permissions=types.ChatPermissions(can_send_messages=False))
            await message.answer(f"🤐 {target.full_name} замьючен.", reply_to_message_id=message.message_id)
        elif action in ["варн", "warn"]:
            await message.answer(f"⚠️ {target.full_name} получил предупреждение!", reply_to_message_id=message.message_id)
    except Exception as e:
        await message.answer(f"Ошибка: {e}. Проверьте права бота.")

# --- ОСНОВНЫЕ КОМАНДЫ ---
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    await message.answer(
        f"👋 Привет, {message.from_user.full_name}!\n"
        "Я Nexus Bot — твой комбайн для игр, майнинга и модерации.\n"
        "Нажми на кнопку ниже, чтобы начать!",
        reply_markup=get_main_menu()
    )

@dp.callback_query(F.data == "menu")
async def show_menu(callback: types.CallbackQuery):
    await callback.message.edit_text("Главное меню:", reply_markup=get_main_menu())

@dp.callback_query(F.data == "profile")
async def show_profile(callback: types.CallbackQuery):
    user = get_user(callback.from_user.id)
    text = (
        f"👤 **Профиль**\n"
        f"ID: `{user['user_id']}`\n"
        f"💰 Баланс: ${user['balance']}\n"
        f"⭐ Уровень: {user['level']}\n"
        f"✨ XP: {user['xp']}/{user['level']*100}\n"
        f"⛏️ Скорость майнинга: {user['mining_speed']}/сек"
    )
    await callback.message.edit_text(text, parse_mode="Markdown")

# --- ИГРА 1: КАЗИНО ---
@dp.callback_query(F.data.startswith("casino_"))
async def casino_game(callback: types.CallbackQuery):
    user = get_user(callback.from_user.id)
    bet_amount = 100
    
    if user['balance'] < bet_amount:
        await callback.answer("❌ Недостаточно средств!", show_alert=True)
        return

    update_balance(callback.from_user.id, -bet_amount)
    
    game_type = callback.data.split("_")[1]
    win = False
    win_amount = 0
    
    if game_type == "777":
        slots = [random.randint(1, 3) for _ in range(3)]
        if slots[0] == slots[1] == slots[2]:
            win = True
            win_amount = bet_amount * 3
            emoji = "🍒🍒🍒"
        else:
            emoji = f"{slots[0]}{slots[1]}{slots[2]}"
    elif game_type == "coin":
        res = random.choice(["head", "tail"])
        # Для простоты считаем что юзер всегда угадал с шансом 50%
        if res == "head": 
            win = True
            win_amount = bet_amount * 2
            emoji = "🪙 Орел"
        else:
            emoji = "🦅 Решка"

    if win:
        update_balance(callback.from_user.id, win_amount)
        add_xp(callback.from_user.id, 10)
        await callback.message.answer(f"✅ Победа! Вы выиграли ${win_amount}\n{emoji}")
    else:
        await callback.message.answer(f"❌ Проигрыш. Попробуй еще раз!\n{emoji}")

@dp.callback_query(F.data == "game_casino")
async def open_casino(callback: types.CallbackQuery):
    await callback.message.edit_text("🎰 Выберите игру (Ставка фиксирована $100):", reply_markup=get_casino_kb())

# --- ИГРА 2: УГАДАЙ ЧИСЛО ---
@dp.callback_query(F.data == "game_guess")
async def start_guess(callback: types.CallbackQuery, state: FSMContext):
    number = random.randint(1, 5)
    await state.update_data(secret_number=number)
    await callback.message.edit_text(
        "🔢 Я загадал число от 1 до 5.\n"
        "Напиши его в чат одним сообщением:"
    )
    await state.set_state(GameStates.guess_number)

@dp.message(GameStates.guess_number)
async def check_guess(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Пиши только цифры!")
        return
    
    data = await state.get_data()
    secret = data.get("secret_number")
    user_num = int(message.text)
    
    if user_num == secret:
        prize = 500
        update_balance(message.from_user.id, prize)
        add_xp(message.from_user.id, 20)
        await message.answer(f"🎉 Верно! Число было {secret}. Твой приз: ${prize}", reply_markup=get_main_menu())
    else:
        await message.answer(f"❌ Мимо. Я загадал {secret}. Попробуй еще раз!", reply_markup=get_main_menu())
    
    await state.clear()

# --- ИГРА 3: МАЙНИНГ (КЛИКЕР) ---
@dp.callback_query(F.data == "game_mining")
async def start_mining(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "⛏️ **Майнинг ферма**\n"
        "Нажимай кнопку 'Добыть' как можно чаще!\n"
        "Каждое нажатие приносит деньги и опыт.",
        reply_markup=InlineKeyboardBuilder().button(text="⛏️ Добыть", callback_data="mine_click").as_markup()
    )

@dp.callback_query(F.data == "mine_click")
async def mine_click(callback: types.CallbackQuery):
    user = get_user(callback.from_user.id)
    reward = int(10 * user['mining_speed'])
    
    # Шанс на поломку или бонус
    event = random.random()
    if event > 0.95:
        reward *= 2
        txt = f"🔥 КРИТИЧЕСКИЙ УСПЕХ! +${reward}"
    elif event < 0.05:
        txt = "⚡ Ферма перегрелась! Подожди 5 секунд."
        await callback.answer(txt, show_alert=True)
        return
    else:
        txt = f"💰 Добыто: +${reward}"

    update_balance(callback.from_user.id, reward)
    add_xp(callback.from_user.id, 1)
    
    # Обновление кнопки
    await callback.message.edit_text(
        f"⛏️ **Майнинг**\n{txt}\nБаланс: ${get_user(callback.from_user.id)['balance']}",
        reply_markup=InlineKeyboardBuilder().button(text="⛏️ Добыть", callback_data="mine_click").as_markup()
    )

# --- ДОНАТ (ЗВЕЗДЫ) ---
# Цены в звездах (XTR)
DONATE_OPTIONS = [
    {"label": "Мешок золота", "amount": 50, "id": "bag_gold", "reward": 5000},
    {"label": "Сундук", "amount": 100, "id": "chest", "reward": 12000},
    {"label": "Шахта", "amount": 250, "id": "mine_lvl", "reward": 0} # Улучшает майнинг
]

@dp.callback_query(F.data == "donate_stars")
async def donate_menu(callback: types.CallbackQuery):
    builder = InlineKeyboardBuilder()
    for item in DONATE_OPTIONS:
        builder.button(text=f"{item['label']} ({item['amount']} ⭐)", callback_data=f"pay_{item['id']}")
    builder.button(text="🔙 Назад", callback_data="menu")
    builder.adjust(1)
    
    await callback.message.edit_text(
        "💎 **Магазин за Звезды (Telegram Stars)**\n"
        "Выберите пакет. Оплата проходит внутри Telegram.",
        reply_markup=builder.as_markup()
    )

@dp.callback_query(F.data.startswith("pay_"))
async def process_donate(callback: types.CallbackQuery):
    item_id = callback.data.split("_")[1]
    item = next((i for i in DONATE_OPTIONS if i['id'] == item_id), None)
    
    if not item:
        return

    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title=item['label'],
        description=f"Пополнение баланса в игре Nexus Bot",
        payload=item['id'],
        provider_token="", # Пусто для звезд
        currency="XTR", # Валюта звезд
        prices=[LabeledPrice(label=item['label'], amount=item['amount'])],
        start_parameter="nexus_donate",
        need_name=False,
        need_phone_number=False,
        need_email=False,
        need_shipping_address=False,
    )

@dp.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(query.id, ok=True)

@dp.message(F.successful_payment)
async def on_successful_payment(message: types.Message):
    item_id = message.successful_payment.invoice_payload
    item = next((i for i in DONATE_OPTIONS if i['id'] == item_id), None)
    
    if item:
        if item['reward'] > 0:
            update_balance(message.from_user.id, item['reward'])
            await message.answer(f"✅ Спасибо за покупку {item['label']}! Вам начислено ${item['reward']}.")
        elif item['id'] == "mine_lvl":
            # Улучшение майнинга
            conn = sqlite3.connect('nexus.db')
            c = conn.cursor()
            c.execute("UPDATE users SET mining_speed = mining_speed + 0.5 WHERE user_id = ?", (message.from_user.id,))
            conn.commit()
            conn.close()
            await message.answer(f"✅ Спасибо! Скорость вашего майнинга увеличена!")
        
        if ADMIN_ID:
            await bot.send_message(ADMIN_ID, f"💰 Донат от {message.from_user.username}: {item['label']}")

# --- ЗАПУСК ---
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
