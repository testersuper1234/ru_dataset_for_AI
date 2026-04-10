import os
import sqlite3
import random
import logging
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.enums import ParseMode

# --- КОНФИГУРАЦИЯ ---
TOKEN = os.getenv("BOT_TOKEN", "ВАШ_ТОКЕН_ЗДЕСЬ")
DB_NAME = "nexus_world.db"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=TOKEN)
dp = Dispatcher()

# --- БАЗА ДАННЫХ ---
def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        balance INTEGER DEFAULT 100,
        xp INTEGER DEFAULT 0,
        level INTEGER DEFAULT 1,
        stars INTEGER DEFAULT 0,
        last_mine_time INTEGER DEFAULT 0
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS inventory (
        user_id INTEGER,
        item_name TEXT,
        rarity TEXT,
        quantity INTEGER DEFAULT 1,
        type TEXT,
        PRIMARY KEY (user_id, item_name, rarity)
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS market (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        seller_id INTEGER,
        item_name TEXT,
        price INTEGER,
        quantity INTEGER
    )''')
    
    conn.commit()
    conn.close()

def get_user(user_id, username="User"):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = c.fetchone()
    if not user:
        c.execute("INSERT INTO users (user_id, username) VALUES (?, ?)", (user_id, username))
        conn.commit()
        user = c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    return user

def update_balance(user_id, amount):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

# --- ИГРОВАЯ СИСТЕМА ---
RARES = ["Обычный", "Необычный", "Редкий", "Эпический", "Легендарный", "Мифический"]
RARE_COLORS = {"Обычный": "", "Необычный": "⚪", "Редкий": "🔵", "Эпический": "🟣", "Легендарный": "🟠", "Мифический": "🔴"}

JOBS = {
    "шахта": ["Уголь", "Железо", "Золото", "Алмаз", "Изумруд", "Небрит"],
    "лес": ["Ветка", "Доска", "Дуб", "Красное дерево", "Эбеновое дерево", "Мировое древо"],
    "рыбалка": ["Карась", "Окунь", "Щука", "Лосось", "Акула", "Левиафан"],
    "охота": ["Шкура", "Мясо", "Клык", "Рога", "Чешуя дракона", "Феникс"],
    "травы": ["Трава", "Цветок", "Корень", "Гриб", "Эликсир жизни", "Амброзия"],
    "энергия": ["Батарейка", "Кристалл", "Плазма", "Ядро", "Анти-материя", "Звезда"]
}

MUTATIONS = ["☣️ Радиоактивный", "🔥 Горячий", "❄️ Ледяной", "⚡ Заряженный", "👻 Призрачный"]

def get_rarity():
    rand = random.random()
    if rand < 0.50: return "Обычный"
    if rand < 0.80: return "Необычный"
    if rand < 0.93: return "Редкий"
    if rand < 0.98: return "Эпический"
    if rand < 0.995: return "Легендарный"
    return "Мифический"

def add_item(user_id, item_name, rarity, q=1, item_type="resource"):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("""INSERT INTO inventory (user_id, item_name, rarity, quantity, type) 
                 VALUES (?, ?, ?, ?, ?)
                 ON CONFLICT(user_id, item_name, rarity) DO UPDATE SET quantity = quantity + ?""",
              (user_id, item_name, rarity, q, item_type, q))
    conn.commit()
    conn.close()

def get_inventory(user_id):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT item_name, rarity, quantity, type FROM inventory WHERE user_id = ?", (user_id,))
    items = c.fetchall()
    conn.close()
    return items

# --- КЛАВИАТУРЫ ---
def main_kb():
    kb = [
        [KeyboardButton(text="🎒 Инвентарь"), KeyboardButton(text="⛏️ Майнинг")],
        [KeyboardButton(text="💰 Баланс"), KeyboardButton(text="🎮 Игры")],
        [KeyboardButton(text="📊 Статистика"), KeyboardButton(text="🛒 Маркет")],
        [KeyboardButton(text="⭐ Донат")]
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def mining_kb():
    kb = [[KeyboardButton(text=k.capitalize())] for k in JOBS.keys()]
    kb.append([KeyboardButton(text="🔙 Назад")])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

# --- ХЕНДЛЕРЫ ---

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    user = get_user(message.from_user.id, message.from_user.username)
    await message.answer(
        f"👋 Привет, {message.from_user.first_name}!\n"
        f"Добро пожаловать в **Nexus World**.\n\n"
        f"Твой баланс: {user[2]} 💰\n"
        f"Уровень: {user[4]}\n\n"
        f"Начни майнить ресурсы, играй в казино и торгуй!",
        reply_markup=main_kb(), parse_mode=ParseMode.MARKDOWN
    )

@dp.message(F.text == "⛏️ Майнинг")
async def cmd_mining_menu(message: types.Message):
    await message.answer("Выберите профессию:", reply_markup=mining_kb())

@dp.message(F.text == "🔙 Назад")
async def cmd_back(message: types.Message):
    await message.answer("Главное меню:", reply_markup=main_kb())

@dp.message(F.text.in_(["Шахта", "Лес", "Рыбалка", "Охота", "Травы", "Энергия"]))
async def process_mining(message: types.Message):
    user_id = message.from_user.id
    job_map = {"Шахта": "шахта", "Лес": "лес", "Рыбалка": "рыбалка", "Охота": "охота", "Травы": "травы", "Энергия": "энергия"}
    job_key = job_map[message.text]
    items_list = JOBS[job_key]
    
    item_base = random.choice(items_list)
    rarity = get_rarity()
    
    # Мутация
    mutation = ""
    if random.random() < 0.05:
        mutation = f" {random.choice(MUTATIONS)}!"
        item_base = f"{item_base}{mutation}"
        
    # Сундук
    chest_msg = ""
    if random.random() < 0.10:
        gold_reward = random.randint(50, 500)
        update_balance(user_id, gold_reward)
        chest_msg = f"\n🎁 **Найден сундук!** Внутри {gold_reward} монет!"
        add_item(user_id, "Сундук", "Редкий", 1, "chest")

    add_item(user_id, item_base, rarity, 1, "resource")
    
    color = RARE_COLORS.get(rarity, "")
    text = (f"⛏️ **Добыча ({job_key})**\n"
            f"Получено: {color}{rarity} {item_base}{color}\n"
            f"{chest_msg}")
    
    await message.answer(text, parse_mode=ParseMode.MARKDOWN)

@dp.message(F.text == "🎒 Инвентарь")
async def cmd_inv(message: types.Message):
    items = get_inventory(message.from_user.id)
    if not items:
        await message.answer("Ваш инвентарь пуст.")
        return
    
    txt = "🎒 **Ваш инвентарь:**\n"
    for name, rare, qty, t in items:
        c = RARE_COLORS.get(rare, "")
        txt += f"- {c}{rare} {name}{c}: x{qty}\n"
    
    # Кнопки действий
    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 Продать всё", callback_data="sell_all")
    kb.button(text="📦 Открыть сундуки", callback_data="open_chests")
    await message.answer(txt, parse_mode=ParseMode.MARKDOWN, reply_markup=kb.as_markup())

@dp.callback_query(F.data == "sell_all")
async def sell_all(callback: types.CallbackQuery):
    items = get_inventory(callback.from_user.id)
    total = 0
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM inventory WHERE user_id = ?", (callback.from_user.id,))
    conn.commit()
    conn.close()
    
    for name, rare, qty, t in items:
        if t == "chest": continue
        base_price = 10
        mult = {"Обычный": 1, "Необычный": 2, "Редкий": 5, "Эпический": 15, "Легендарный": 50, "Мифический": 200}
        total += base_price * mult.get(rare, 1) * qty
    
    update_balance(callback.from_user.id, total)
    await callback.message.answer(f"💰 Продано на {total} монет!")

@dp.callback_query(F.data == "open_chests")
async def open_chests(callback: types.CallbackQuery):
    items = get_inventory(callback.from_user.id)
    chests = [i for i in items if i[3] == "chest"]
    if not chests:
        await callback.answer("Нет сундуков!", show_alert=True)
        return
    
    msg = "🎁 **Открытие сундуков:**\n"
    total_gold = 0
    for ch in chests:
        reward = random.randint(100, 1000)
        total_gold += reward
        msg += f"- Сундук: {reward} 💰\n"
        # Шанс на зелье
        if random.random() < 0.3:
            potion = random.choice(["Зелье силы", "Зелье скорости", "Зелье удачи"])
            add_item(callback.from_user.id, potion, "Эпический", 1, "potion")
            msg += f"  🧪 Найдено: {potion}!\n"
    
    update_balance(callback.from_user.id, total_gold)
    # Удаляем сундуки
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM inventory WHERE user_id = ? AND type = 'chest'", (callback.from_user.id,))
    conn.commit()
    conn.close()
    
    await callback.message.answer(msg, parse_mode=ParseMode.MARKDOWN)

@dp.message(F.text == "💰 Баланс")
async def cmd_bal(message: types.Message):
    user = get_user(message.from_user.id)
    await message.answer(f"💳 Баланс: {user[2]} 💰\n⭐ Звезды: {user[5]}")

# --- ИГРЫ ---

@dp.message(F.text == "🎮 Игры")
async def cmd_games_menu(message: types.Message):
    kb = InlineKeyboardBuilder()
    kb.button(text="🎰 Казино (All-In)", callback_data="casino_all")
    kb.button(text="❓ Угадай число (1-10)", callback_data="guess_start")
    await message.answer("Выберите игру:", reply_markup=kb.as_markup())

@dp.callback_query(F.data == "casino_all")
async def casino_all(callback: types.CallbackQuery):
    user = get_user(callback.from_user.id)
    bet = user[2]
    if bet <= 0:
        await callback.answer("Нет денег! Начните майнить.", show_alert=True)
        return
    
    # Списываем ставку
    update_balance(callback.from_user.id, -bet)
    
    win = random.random() < 0.45 # 45% шанс победы
    if win:
        prize = int(bet * 2.5)
        update_balance(callback.from_user.id, prize)
        await callback.message.answer(f"🎰 **JACKPOT!**\nСтавка: {bet}\nВыигрыш: {prize} 💰")
    else:
        await callback.message.answer(f"🎰 **Проигрыш**\nВы потеряли {bet} монет. Не сдавайтесь!")

class GuessNum(StatesGroup):
    waiting = State()

@dp.callback_query(F.data == "guess_start")
async def start_guess(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(GuessNum.waiting)
    await callback.message.answer("Я загадал число от 1 до 10. Введите ваше предположение:")
    await callback.answer()

@dp.message(GuessNum.waiting)
async def check_guess(message: types.Message, state: FSMContext):
    try:
        num = int(message.text)
        target = random.randint(1, 10)
        if num == target:
            prize = 150
            update_balance(message.from_user.id, prize)
            await message.answer(f"✅ **Верно!** Было {target}. Приз: {prize} 💰")
        else:
            await message.answer(f"❌ Мимо. Было {target}. Попробуй еще раз!")
            return # Не очищаем состояние, чтобы можно было попробовать снова
    except:
        await message.answer("Введите число от 1 до 10!")
        return
    finally:
        await state.clear()

# --- МОДЕРАЦИЯ (БЕЗ СЛЭШЕЙ) ---
ADMIN_WORDS = {
    "бан": "ban", "ban": "ban",
    "кик": "kick", "kick": "kick",
    "мьют": "mute", "mute": "mute", "тишина": "mute",
    "варн": "warn", "warn": "warn", "пред": "warn"
}

@dp.message(F.reply_to_message)
async def admin_action(message: types.Message):
    chat_member = await message.chat.get_member(message.from_user.id)
    if chat_member.status not in ['administrator', 'creator']:
        return

    text = message.text.lower().strip()
    if text not in ADMIN_WORDS:
        return

    target = message.reply_to_message.from_user
    if target.id == message.bot.id: return

    action = ADMIN_WORDS[text]
    
    try:
        if action == "ban":
            await message.chat.ban(target.id)
            await message.reply_to_message.reply(f"🔨 {target.first_name} забанен навсегда.")
        elif action == "kick":
            await message.chat.kick(target.id)
            await message.chat.unban(target.id)
            await message.reply_to_message.reply(f"🦵 {target.first_name} кикнут.")
        elif action == "mute":
            await message.chat.restrict(target.id, until_date=datetime.now()+timedelta(hours=1), permissions=types.ChatPermissions(can_send_messages=False))
            await message.reply_to_message.reply(f"🤫 {target.first_name} замьючен на 1 час.")
        elif action == "warn":
            await message.reply_to_message.reply(f"⚠️ {target.first_name} получил предупреждение!")
    except Exception as e:
        await message.answer(f"Ошибка: {e}. Проверьте права бота.")

# --- АНАЛИТИКА ---
@dp.message(F.text == "📊 Статистика")
async def cmd_stats(message: types.Message):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users")
    total_users = c.fetchone()[0]
    c.execute("SELECT SUM(balance) FROM users")
    total_money = c.fetchone()[0] or 0
    c.execute("SELECT COUNT(*) FROM inventory")
    total_items = c.fetchone()[0]
    conn.close()
    
    txt = (f"📊 **Статистика Nexus World**:\n"
           f"👥 Игроков: {total_users}\n"
           f"💰 Денег в экономике: {total_money}\n"
           f"🎒 Предметов добыто: {total_items}\n"
           f"🔥 Статус: Онлайн")
    await message.answer(txt, parse_mode=ParseMode.MARKDOWN)

# --- РП КОМАНДЫ (БЕЗ СЛЭШЕЙ, ЧЕРЕЗ ОТВЕТ) ---
RP_ACTIONS = {
    "ударь": ["ударил", "пнул", "отвесил люлей"],
    "обними": ["обнял", "прижал к сердцу", "уютно укутал"],
    "убей": ["уничтожил", "стер в порошок", "отправил в небытие"],
    "полечи": ["исцелил", "наложил повязку", "воскресил"],
    "поцелуй": ["поцеловал", "чмокнул", "послал воздушный поцелуй"]
}

@dp.message(F.reply_to_message)
async def rp_action(message: types.Message):
    text = message.text.lower().strip()
    if text not in RP_ACTIONS:
        return
    
    # Проверяем, что это не команда админа (админ приоритетнее)
    chat_member = await message.chat.get_member(message.from_user.id)
    if chat_member.status in ['administrator', 'creator'] and text in ADMIN_WORDS:
        return # Пропускаем, это модерация

    target = message.reply_to_message.from_user
    verb = random.choice(RP_ACTIONS[text])
    
    emojis = {
        "ударь": "💥", "обними": "❤️", "убей": "💀", "полечи": "✨", "поцелуй": "💋"
    }
    
    await message.answer(f"⚔️ **{message.from_user.first_name}** {verb} **{target.first_name}**! {emojis.get(text, '')}")

# --- ДОНАТ (Telegram Stars) ---
@dp.message(F.text == "⭐ Донат")
async def cmd_donate(message: types.Message):
    kb = InlineKeyboardBuilder()
    kb.button(text="⭐ 50 Звёзд (1000 💰)", callback_data="donate_50")
    kb.button(text="⭐⭐ 200 Звёзд (5000 💰)", callback_data="donate_200")
    kb.button(text="⭐⭐⭐ 500 Звёзд (VIP)", callback_data="donate_500")
    await message.answer(
        "🌟 **Поддержка проекта**\n\n"
        "Покупайте звёзды за реальные деньги и получайте игровую валюту!\n"
        "Курс: 1 Звезда = 20 Монет\n"
        "VIP статус дает x2 к добыче.",
        reply_markup=kb.as_markup(), parse_mode=ParseMode.MARKDOWN
    )

@dp.callback_query(F.data.startswith("donate_"))
async def process_donate(callback: types.CallbackQuery):
    await callback.answer("Функция оплаты через Telegram Stars будет доступна после подключения платежной системы.", show_alert=True)
    # Здесь должна быть логика invoicing через bot.send_invoice

# --- ЗАПУСК ---
async def main():
    init_db()
    logger.info("Nexus World Bot starting...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
