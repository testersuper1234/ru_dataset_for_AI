import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandStart, ChatMemberUpdated
from aiogram.types import Message, ChatMemberAdministrator, ChatMemberBanned, ChatMemberLeft, ChatMemberMember, ChatMemberRestricted
from aiogram.enums import ParseMode
from aiogram.utils.markdown import hbold, hlink

# Вставьте сюда токен, полученный от @BotFather
BOT_TOKEN = "ВАШ_ТОКЕН_ЗДЕСЬ"

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Инициализация бота и диспетчера
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- Команды ---

@dp.message(CommandStart())
async def cmd_start(message: Message):
    """Обработчик команды /start"""
    await message.answer(
        f"Привет, {hbold(message.from_user.full_name)}!\n"
        "Я ваш новый помощник в чате, аналог Ирисы.\n"
        "Используйте /help, чтобы узнать мои команды."
    )

@dp.message(Command("help"))
async def cmd_help(message: Message):
    """Обработчик команды /help"""
    help_text = (
        f"{hbold('Список команд:')}\n\n"
        "/start - Запустить бота\n"
        "/help - Показать эту справку\n"
        "/ban - Забанить пользователя (ответьте на сообщение)\n"
        "/kick - Выгнать пользователя (ответьте на сообщение)\n"
        "/pin - Закрепить сообщение (ответьте на сообщение)\n"
        "\n"
        "Я также умею приветствовать новых участников!"
    )
    await message.answer(help_text, parse_mode=ParseMode.HTML)

@dp.message(Command("ban"))
async def cmd_ban(message: Message):
    """Команда /ban для администраторов"""
    if not await is_admin(message.chat.id, message.from_user.id):
        await message.answer("У вас нет прав для использования этой команды.")
        return

    if message.reply_to_message:
        user_id = message.reply_to_message.from_user.id
        try:
            await bot.ban_chat_member(chat_id=message.chat.id, user_id=user_id)
            await message.answer(f"Пользователь {hbold(message.reply_to_message.from_user.full_name)} был забанен.", parse_mode=ParseMode.HTML)
        except Exception as e:
            await message.answer(f"Ошибка при бане: {e}")
    else:
        await message.answer("Ответьте на сообщение пользователя, которого хотите забанить.")

@dp.message(Command("kick"))
async def cmd_kick(message: Message):
    """Команда /kick для администраторов"""
    if not await is_admin(message.chat.id, message.from_user.id):
        await message.answer("У вас нет прав для использования этой команды.")
        return

    if message.reply_to_message:
        user_id = message.reply_to_message.from_user.id
        try:
            await bot.kick_chat_member(chat_id=message.chat.id, user_id=user_id)
            # Разбаниваем сразу, чтобы пользователь мог вернуться (эффект кика)
            await bot.unban_chat_member(chat_id=message.chat.id, user_id=user_id)
            await message.answer(f"Пользователь {hbold(message.reply_to_message.from_user.full_name)} был выгнан.", parse_mode=ParseMode.HTML)
        except Exception as e:
            await message.answer(f"Ошибка при кике: {e}")
    else:
        await message.answer("Ответьте на сообщение пользователя, которого хотите выгнать.")

@dp.message(Command("pin"))
async def cmd_pin(message: Message):
    """Команда /pin для закрепления сообщения"""
    if not await is_admin(message.chat.id, message.from_user.id):
        await message.answer("У вас нет прав для использования этой команды.")
        return

    if message.reply_to_message:
        try:
            await bot.pin_chat_message(chat_id=message.chat.id, message_id=message.reply_to_message.message_id)
            await message.answer("Сообщение закреплено!")
        except Exception as e:
            await message.answer(f"Ошибка при закреплении: {e}")
    else:
        await message.answer("Ответьте на сообщение, которое хотите закрепить.")

# --- Приветствие новых участников ---

@dp.chat_member()
async def chat_member_handler(message: ChatMemberUpdated):
    """Отслеживает вход новых участников"""
    old_status = message.old_chat_member.status
    new_status = message.new_chat_member.status
    
    # Если статус изменился на участника (и не был ограничен или забанен до этого)
    if new_status in [ChatMemberMember.status, ChatMemberRestricted.status]:
        if old_status in [ChatMemberLeft.status, ChatMemberBanned.status]:
            user = message.new_chat_member.user
            welcome_text = (
                f"Добро пожаловать, {hlink(user.full_name, user.id)}!\n"
                f"Мы рады видеть вас в чате {hbold(message.chat.title)}."
            )
            await message.answer(welcome_text, parse_mode=ParseMode.HTML)

# --- Вспомогательные функции ---

async def is_admin(chat_id: int, user_id: int) -> bool:
    """Проверяет, является ли пользователь администратором"""
    member = await bot.get_chat_member(chat_id, user_id)
    return member.status in [ChatMemberAdministrator.status, "creator"]

# --- Запуск ---

async def main():
    logging.info("Запуск бота...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("Бот остановлен.")
