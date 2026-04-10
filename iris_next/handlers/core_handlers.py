from aiogram import Router, F, types
from aiogram.filters import Command, ChatMemberUpdatedFilter
from aiogram.types import Message, ChatMemberUpdated
from aiogram.utils.markdown import hbold, hlink
import re
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.db_manager import (
    add_user, get_user, update_karma, add_warn, reset_warns,
    get_chat_settings, set_welcome_text, toggle_anti_spam,
    add_blacklist_link, get_blacklist_links
)

router = Router()

# --- Основные команды ---

@router.message(Command("start"))
async def cmd_start(message: Message):
    await add_user(message.from_user.id, message.from_user.username)
    await message.answer(
        f"Привет, {hbold(message.from_user.full_name)}! Я новый Ириса.\n"
        "Используйте /help для списка команд."
    )

@router.message(Command("help"))
async def cmd_help(message: Message):
    help_text = (
        f"{hbold('Список команд:')}\n\n"
        "/start - Запустить бота\n"
        "/help - Показать эту справку\n"
        "/karma - Проверить карму\n"
        "+ (ответ) - Плюс в карму\n"
        "- (ответ) - Минус в карму\n"
        "/warn - Выдать предупреждение (админ)\n"
        "/delwarn - Снять предупреждения (админ)\n"
        "/ban - Забанить (админ)\n"
        "/kick - Кикнуть (админ)\n"
        "/pin - Закрепить сообщение (админ)\n"
        "/setwelcome [текст] - Настроить приветствие\n"
        "/antispam on/off - Вкл/выкл анти-спам\n"
        "/blacklist add/del/list - Управление черным списком ссылок\n"
        "/chatid - Узнать ID чата\n"
        "/me - Информация о пользователе"
    )
    await message.answer(help_text)

@router.message(Command("chatid"))
async def cmd_chatid(message: Message):
    await message.answer(f"ID чата: <code>{message.chat.id}</code>")

@router.message(Command("me"))
async def cmd_me(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await add_user(message.from_user.id, message.from_user.username)
        user = await get_user(message.from_user.id)
    
    karma = user[2] if user else 0
    warns = user[3] if user else 0
    
    text = (
        f"{hbold('Информация о вас:')}\n"
        f"Имя: {message.from_user.full_name}\n"
        f"Юзернейм: @{message.from_user.username or 'нет'}\n"
        f"Карма: {karma}\n"
        f"Предупреждения: {warns}/3"
    )
    await message.answer(text)

# --- Система Кармы ---

@router.message(F.text.startswith("+") | F.text.startswith("-"))
async def karma_change(message: Message):
    if not message.reply_to_message:
        return
    
    target_user = message.reply_to_message.from_user
    if target_user.id == message.from_user.id:
        return  # Нельзя менять свою карму
    
    delta = 1 if message.text.startswith("+") else -1
    
    # Простая защита от спама кармы (можно усложнить)
    await update_karma(target_user.id, delta)
    
    action = "увеличена" if delta > 0 else "уменьшена"
    await message.answer(
        f"Карма пользователя {hlink(target_user.full_name, target_user.id)} {action}!",
        disable_web_page_preview=True
    )

@router.message(Command("karma"))
async def cmd_karma(message: Message):
    target_id = message.from_user.id
    if message.reply_to_message:
        target_id = message.reply_to_message.from_user.id
    
    user = await get_user(target_id)
    if not user:
        await add_user(target_id, None)
        user = await get_user(target_id)
    
    karma = user[2] if user else 0
    name = message.reply_to_message.from_user.full_name if message.reply_to_message else "Ваша"
    
    await message.answer(f"{name} карма: {karma}")

# --- Модерация (Админ команды) ---

@router.message(Command("warn"))
async def cmd_warn(message: Message):
    if not await is_admin(message.bot, message.chat.id, message.from_user.id):
        return
    
    if not message.reply_to_message:
        await message.answer("Ответьте на сообщение пользователя для выдачи варна.")
        return
    
    target = message.reply_to_message.from_user
    if target.id == message.from_user.id or await is_admin(message.bot, message.chat.id, target.id):
        await message.answer("Нельзя выдать варн администратору или себе.")
        return
    
    warns_count = await add_warn(target.id)
    
    if warns_count >= 3:
        try:
            await message.chat.ban_member(target.id)
            await message.answer(f"Пользователь {target.full_name} забанен после 3 предупреждений!")
        except Exception as e:
            await message.answer(f"Не удалось забанить: {e}")
    else:
        await message.answer(f"Предупреждение! У пользователя {target.full_name} теперь {warns_count}/3 варнов.")

@router.message(Command("delwarn"))
async def cmd_delwarn(message: Message):
    if not await is_admin(message.bot, message.chat.id, message.from_user.id):
        return
    
    if not message.reply_to_message:
        return
    
    target = message.reply_to_message.from_user
    await reset_warns(target.id)
    await message.answer(f"Предупреждения с пользователя {target.full_name} сняты.")

@router.message(Command("ban"))
async def cmd_ban(message: Message):
    if not await is_admin(message.bot, message.chat.id, message.from_user.id):
        return
    
    if not message.reply_to_message and not message.text.split()[1:]:
        await message.answer("Ответьте на сообщение или укажите юзернейм/id.")
        return
    
    target_id = None
    if message.reply_to_message:
        target_id = message.reply_to_message.from_user.id
    else:
        # Попытка парсинга ID или юзернейма (упрощенно)
        arg = message.text.split()[1]
        if arg.isdigit():
            target_id = int(arg)
    
    if target_id:
        try:
            await message.chat.ban_member(target_id)
            await message.answer("Пользователь забанен.")
        except Exception as e:
            await message.answer(f"Ошибка бана: {e}")

@router.message(Command("kick"))
async def cmd_kick(message: Message):
    if not await is_admin(message.bot, message.chat.id, message.from_user.id):
        return
    
    if not message.reply_to_message:
        return
    
    target = message.reply_to_message.from_user
    try:
        await message.chat.ban_member(target.id)
        await message.chat.unban_member(target.id)
        await message.answer(f"Пользователь {target.full_name} кикнут.")
    except Exception as e:
        await message.answer(f"Ошибка кика: {e}")

@router.message(Command("pin"))
async def cmd_pin(message: Message):
    if not await is_admin(message.bot, message.chat.id, message.from_user.id):
        return
    
    if not message.reply_to_message:
        return
    
    try:
        await message.reply_to_message.pin(disable_notification=True)
        await message.answer("Сообщение закреплено.")
    except Exception as e:
        await message.answer(f"Ошибка закрепления: {e}")

# --- Настройки Чата ---

@router.message(Command("setwelcome"))
async def cmd_setwelcome(message: Message):
    if not await is_admin(message.bot, message.chat.id, message.from_user.id):
        return
    
    text = message.text.replace("/setwelcome", "").strip()
    if not text and not message.reply_to_message:
        await message.answer("Укажите текст приветствия или ответьте на сообщение с ним.")
        return
    
    welcome_text = text if text else message.reply_to_message.text
    await set_welcome_text(message.chat.id, welcome_text)
    await message.answer("Текст приветствия сохранен!")

@router.message(Command("antispam"))
async def cmd_antispam(message: Message):
    if not await is_admin(message.bot, message.chat.id, message.from_user.id):
        return
    
    args = message.text.split()
    if len(args) < 2 or args[1].lower() not in ["on", "off"]:
        await message.answer("Используйте: /antispam on или /antispam off")
        return
    
    enabled = args[1].lower() == "on"
    await toggle_anti_spam(message.chat.id, enabled)
    status = "включен" if enabled else "отключен"
    await message.answer(f"Анти-спам {status}.")

@router.message(Command("blacklist"))
async def cmd_blacklist(message: Message):
    if not await is_admin(message.bot, message.chat.id, message.from_user.id):
        return
    
    args = message.text.split()
    if len(args) < 2:
        await message.answer("Используйте: /blacklist add [ссылка], /blacklist del [ссылка], /blacklist list")
        return
    
    action = args[1].lower()
    
    if action == "add":
        if len(args) < 3:
            await message.answer("Укажите ссылку для добавления.")
            return
        pattern = args[2]
        await add_blacklist_link(message.chat.id, pattern)
        await message.answer(f"Ссылка {pattern} добавлена в черный список.")
    
    elif action == "del":
        # Для простоты удаляем точное совпадение (в реальном боте нужно делать выбор)
        await message.answer("Функция удаления по имени пока не реализована в демо-версии.")
    
    elif action == "list":
        links = await get_blacklist_links(message.chat.id)
        if not links:
            await message.answer("Черный список пуст.")
        else:
            await message.answer("Запрещенные ссылки:\n" + "\n".join(links))

# --- Приветствие новых участников ---

@router.chat_member(ChatMemberUpdatedFilter(member_status_changed=["member"]))
async def new_member_handler(event: ChatMemberUpdated):
    chat = event.chat
    user = event.new_chat_member.user
    
    await add_user(user.id, user.username)
    
    settings = await get_chat_settings(chat.id)
    welcome_text = None
    if settings and settings[1]:
        welcome_text = settings[1]
    
    if welcome_text:
        msg_text = welcome_text.format(
            user=user.mention_html(),
            name=user.full_name,
            chat=chat.title
        )
        await event.bot.send_message(chat.id, msg_text, parse_mode="HTML")
    else:
        await event.bot.send_message(
            chat.id,
            f"Добро пожаловать, {user.mention_html()}!",
            parse_mode="HTML"
        )

# --- Анти-спам и Черный список ссылок ---

@router.message(F.text)
async def check_spam(message: Message):
    if message.chat.type == "private":
        return
    
    settings = await get_chat_settings(message.chat.id)
    if not settings or not settings[2]: # anti_spam_enabled
        return
    
    # Проверка черного списка ссылок
    blacklisted = await get_blacklist_links(message.chat.id)
    for pattern in blacklisted:
        if pattern in message.text:
            try:
                await message.delete()
                await message.answer(f"Сообщение удалено: обнаружена запрещенная ссылка ({pattern}).", delete_after=5)
            except:
                pass
            return

# --- Хелперы ---

async def is_admin(bot, chat_id, user_id):
    member = await bot.get_chat_member(chat_id, user_id)
    return member.status in ["administrator", "creator"]
