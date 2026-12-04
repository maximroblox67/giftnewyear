import asyncio
import json
import os
from maxapi import Bot, Dispatcher, F
from maxapi.types import MessageCreated, MessageCallback, CallbackButton
from maxapi.utils.inline_keyboard import InlineKeyboardBuilder

TOKEN = "f9LHodD0cOI7P9Vcd_4A9oKi3B1MQMWihZf9CjaBDDZq3scrsBsm85rsBAlH3nA2VhfxTCQ-YdcG2AhWV93O"
DATA_FILE = "family_data.json"

ROLES = {
    "mom": "Мама",
    "dad": "Папа",
    "sister": "Сестра",
    "me": "Максим"
}

bot = Bot(TOKEN)
dp = Dispatcher()

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            data.setdefault("wishlists", {k: [] for k in ROLES})
            data.setdefault("adding_wish", [])
            return data
    return {
        "users": {},
        "active_room": {},
        "wishlists": {k: [] for k in ROLES},
        "adding_wish": []
    }

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# Клавиатура выбора роли
def get_role_keyboard(data):
    kb = InlineKeyboardBuilder()
    taken_roles = set(data["users"].values())
    for key, name in ROLES.items():
        if key not in taken_roles:
            kb.row(CallbackButton(text=f"Я — {name}", payload=f"role:{key}"))
    return kb.as_markup()

# Главное меню (комнаты + свой вишлист)
def get_main_menu(my_role):
    kb = InlineKeyboardBuilder()
    for key, name in ROLES.items():
        if key != my_role:
            kb.row(CallbackButton(text=f"🎁 Подарок: {name}", payload=f"room:{key}"))
    kb.row(CallbackButton(text="📝 Мой вишлист", payload="my_wish"))
    return kb.as_markup()

# Клавиатура внутри комнаты подарка
def get_room_keyboard(target_role):
    kb = InlineKeyboardBuilder()
    kb.row(CallbackButton(text=f"👀 Посмотреть вишлист ({ROLES[target_role]})", payload=f"view_wish:{target_role}"))
    kb.row(CallbackButton(text="🔙 В главное меню", payload="back_main"))
    return kb.as_markup()

# Клавиатура управления своим вишлистом
def get_my_wish_keyboard():
    kb = InlineKeyboardBuilder()
    kb.row(CallbackButton(text="➕ Добавить желание", payload="add_wish"))
    kb.row(CallbackButton(text="🗑 Очистить мой вишлист", payload="clear_wish"))
    kb.row(CallbackButton(text="🔙 В главное меню", payload="back_main"))
    return kb.as_markup()

def format_wishlist(role_key, data):
    items = data["wishlists"].get(role_key, [])
    if not items:
        return f"Вишлист ({ROLES[role_key]}) пока пуст 🤷‍♂️"
    lines = [f"{i}. {item}" for i, item in enumerate(items, 1)]
    return f"📜 **Вишлист — {ROLES[role_key]}:**\n\n" + "\n".join(lines)

@dp.message_created(F.message.body.text == "/start")
async def cmd_start(event: MessageCreated):
    data = load_data()
    uid = str(event.message.sender.user_id)
    
    if uid in data["adding_wish"]:
        data["adding_wish"].remove(uid)
        save_data(data)

    if uid in data["users"]:
        my_role = data["users"][uid]
        await event.message.answer(
            f"С возвращением, {ROLES[my_role]}! Выбери действие:",
            attachments=[get_main_menu(my_role)]
        )
    else:
        await event.message.answer(
            "Привет! Выбери, кто ты из семьи (каждую роль можно занять только один раз):",
            attachments=[get_role_keyboard(data)]
        )

@dp.message_callback(F.callback.payload == "back_main")
async def back_to_main(event: MessageCallback):
    data = load_data()
    uid = str(event.callback.user.user_id)
    if uid in data["adding_wish"]:
        data["adding_wish"].remove(uid)
        save_data(data)
    
    my_role = data["users"].get(uid)
    if my_role:
        await event.message.answer(
            "Главное меню:",
            attachments=[get_main_menu(my_role)]
        )

@dp.message_callback(F.callback.payload.startswith("role:"))
async def select_role(event: MessageCallback):
    data = load_data()
    uid = str(event.callback.user.user_id)
    role_key = event.callback.payload.split(":")[1]

    if role_key in data["users"].values():
        await event.answer(text="Эту роль уже кто-то занял!")
        return

    data["users"][uid] = role_key
    save_data(data)

    await event.message.answer(
        f"Отлично, записал тебя как **{ROLES[role_key]}**!\nВыбери комнату или заполни свой вишлист:",
        attachments=[get_main_menu(role_key)]
    )

@dp.message_callback(F.callback.payload.startswith("room:"))
async def select_room(event: MessageCallback):
    data = load_data()
    uid = str(event.callback.user.user_id)
    target_role = event.callback.payload.split(":")[1]

    if uid not in data["users"]:
        await event.answer(text="Сначала нажми /start и выбери роль.")
        return

    if uid in data["adding_wish"]:
        data["adding_wish"].remove(uid)

    data["active_room"][uid] = target_role
    save_data(data)

    await event.message.answer(
        f"🤫 Ты в тайной комнате: **Подарок для ({ROLES[target_role]})**.\n"
        f"Всё, что ты сейчас напишешь, увидят только остальные двое участников!",
        attachments=[get_room_keyboard(target_role)]
    )

# --- БЛОК ВИШЛИСТОВ ---

@dp.message_callback(F.callback.payload == "my_wish")
async def open_my_wish(event: MessageCallback):
    data = load_data()
    uid = str(event.callback.user.user_id)
    my_role = data["users"].get(uid)
    if not my_role:
        return

    text = format_wishlist(my_role, data)
    await event.message.answer(text, attachments=[get_my_wish_keyboard()])

@dp.message_callback(F.callback.payload == "add_wish")
async def start_add_wish(event: MessageCallback):
    data = load_data()
    uid = str(event.callback.user.user_id)
    if uid not in data["adding_wish"]:
        data["adding_wish"].append(uid)
        save_data(data)

    await event.message.answer(
        "✍️ Напиши следующим сообщением то, что хочешь добавить в свой вишлист (можно со ссылкой):"
    )

@dp.message_callback(F.callback.payload == "clear_wish")
async def clear_my_wish(event: MessageCallback):
    data = load_data()
    uid = str(event.callback.user.user_id)
    my_role = data["users"].get(uid)
    if my_role:
        data["wishlists"][my_role] = []
        save_data(data)
        await event.message.answer(
            "🗑 Твой вишлист очищен!",
            attachments=[get_my_wish_keyboard()]
        )

@dp.message_callback(F.callback.payload.startswith("view_wish:"))
async def view_target_wish(event: MessageCallback):
    data = load_data()
    target_role = event.callback.payload.split(":")[1]
    text = format_wishlist(target_role, data)
    await event.message.answer(text, attachments=[get_room_keyboard(target_role)])

# --- ОБРАБОТКА ТЕКСТА ---

@dp.message_created()
async def handle_text(event: MessageCreated):
    data = load_data()
    uid = str(event.message.sender.user_id)
    text = event.message.body.text

    if not text or text.startswith("/"):
        return

    if uid not in data["users"]:
        await event.message.answer("Нажми /start, чтобы выбрать свою роль в семье.")
        return

    my_role = data["users"][uid]

    # Если пользователь в режиме добавления в свой вишлист
    if uid in data["adding_wish"]:
        data["wishlists"][my_role].append(text)
        data["adding_wish"].remove(uid)
        save_data(data)
        await event.message.answer(
            f"✅ Добавлено в твой вишлист!\n\n{format_wishlist(my_role, data)}",
            attachments=[get_my_wish_keyboard()]
        )
        return

    # Если не выбрана комната для обсуждения
    if uid not in data["active_room"]:
        await event.message.answer(
            "Сначала выбери действие в меню:",
            attachments=[get_main_menu(my_role)]
        )
        return

    # Пересылка в тайную комнату
    target_role = data["active_room"][uid]
    forward_text = f"🎄 **[Подарок: {ROLES[target_role]}]**\n💬 **{ROLES[my_role]}**: {text}"

    for other_uid, other_role in data["users"].items():
        if other_uid != uid and other_role != target_role:
            try:
                await bot.send_message(user_id=int(other_uid), text=forward_text)
            except Exception as e:
                print(f"Ошибка отправки {other_role}: {e}")

async def main():
    await bot.delete_webhook()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
