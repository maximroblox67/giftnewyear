import asyncio
import json
import os
import aiohttp

TOKEN = os.getenv("BOT_TOKEN")
API_URL = "https://platform-api2.max.ru"
DATA_FILE = "family_data.json"

ROLES = {
    "mom": "Ирина",
    "dad": "Руслан",
    "sister": "Милана",
    "me": "Максим"
}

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

# --- КЛАВИАТУРЫ ---

def make_keyboard(rows):
    return [{
        "type": "inline_keyboard",
        "payload": {"buttons": rows}
    }]

def get_role_keyboard(data):
    taken = set(data["users"].values())
    rows = [
        [{"type": "callback", "text": f"Я — {name}", "payload": f"role:{key}"}]
        for key, name in ROLES.items() if key not in taken
    ]
    return make_keyboard(rows)

def get_main_menu(my_role):
    rows = [
        [{"type": "callback", "text": f"🎁 Подарок: {name}", "payload": f"room:{key}"}]
        for key, name in ROLES.items() if key != my_role
    ]
    rows.append([{"type": "callback", "text": "📝 Мой вишлист", "payload": "my_wish"}])
    return make_keyboard(rows)

def get_room_keyboard(target_role):
    return make_keyboard([
        [{"type": "callback", "text": f"👀 Посмотреть вишлист ({ROLES[target_role]})", "payload": f"view_wish:{target_role}"}],
        [{"type": "callback", "text": "🔙 В главное меню", "payload": "back_main"}]
    ])

def get_my_wish_keyboard():
    return make_keyboard([
        [{"type": "callback", "text": "➕ Добавить желание", "payload": "add_wish"}],
        [{"type": "callback", "text": "🗑 Очистить мой вишлист", "payload": "clear_wish"}],
        [{"type": "callback", "text": "🔙 В главное меню", "payload": "back_main"}]
    ])

def format_wishlist(role_key, data):
    items = data["wishlists"].get(role_key, [])
    if not items:
        return f"Вишлист ({ROLES[role_key]}) пока пуст 🤷‍♂️"
    lines = [f"{i}. {item}" for i, item in enumerate(items, 1)]
    return f"📜 **Вишлист — {ROLES[role_key]}:**\n\n" + "\n".join(lines)

# --- ЗАПРОСЫ К API MAX ---

async def api_request(session, method, path, params=None, json_data=None):
    headers = {"Authorization": TOKEN}
    url = f"{API_URL}{path}"
    try:
        async with session.request(method, url, headers=headers, params=params, json=json_data, timeout=40) as resp:
            return await resp.json()
    except Exception as e:
        print(f"API error ({path}): {e}")
        return {}

async def send_msg(session, user_id, text, attachments=None):
    body = {"text": text, "format": "markdown"}
    if attachments:
        body["attachments"] = attachments
    await api_request(session, "POST", "/messages", params={"user_id": int(user_id)}, json_data=body)

async def answer_callback(session, callback_id, notification=None):
    body = {}
    if notification:
        body["notification"] = notification
    await api_request(session, "POST", "/answers", params={"callback_id": callback_id}, json_data=body)

# --- ЛОГИКА БОТА ---

async def handle_update(session, upd):
    upd_type = upd.get("update_type")
    data = load_data()

    # 1. Нажатия на кнопки
    if upd_type == "message_callback":
        cb = upd.get("callback", {})
        cb_id = cb.get("callback_id")
        payload = cb.get("payload", "")
        uid = str(cb.get("user", {}).get("user_id", ""))
        await answer_callback(session, cb_id)

        if payload == "back_main":
            if uid in data["adding_wish"]:
                data["adding_wish"].remove(uid)
                save_data(data)
            my_role = data["users"].get(uid)
            if my_role:
                await send_msg(session, uid, "Главное меню:", get_main_menu(my_role))

        elif payload.startswith("role:"):
            role_key = payload.split(":")[1]
            if role_key in data["users"].values():
                await send_msg(session, uid, "Эту роль уже кто-то занял!")
                return
            data["users"][uid] = role_key
            save_data(data)
            await send_msg(
                session, uid,
                f"Отлично, записал тебя как **{ROLES[role_key]}**!\nВыбери комнату или заполни свой вишлист:",
                get_main_menu(role_key)
            )

        elif payload.startswith("room:"):
            if uid not in data["users"]:
                await send_msg(session, uid, "Сначала нажми /start и выбери роль.")
                return
            target_role = payload.split(":")[1]
            if uid in data["adding_wish"]:
                data["adding_wish"].remove(uid)
            data["active_room"][uid] = target_role
            save_data(data)
            await send_msg(
                session, uid,
                f"🤫 Ты в тайной комнате: **Подарок для ({ROLES[target_role]})**.\n"
                f"Всё, что ты сейчас напишешь, увидят только остальные двое участников!",
                get_room_keyboard(target_role)
            )

        elif payload == "my_wish":
            my_role = data["users"].get(uid)
            if my_role:
                await send_msg(session, uid, format_wishlist(my_role, data), get_my_wish_keyboard())

        elif payload == "add_wish":
            if uid not in data["adding_wish"]:
                data["adding_wish"].append(uid)
                save_data(data)
            await send_msg(session, uid, "✍️ Напиши следующим сообщением то, что хочешь добавить в свой вишлист (можно со ссылкой):")

        elif payload == "clear_wish":
            my_role = data["users"].get(uid)
            if my_role:
                data["wishlists"][my_role] = []
                save_data(data)
                await send_msg(session, uid, "🗑 Твой вишлист очищен!", get_my_wish_keyboard())

        elif payload.startswith("view_wish:"):
            target_role = payload.split(":")[1]
            await send_msg(session, uid, format_wishlist(target_role, data), get_room_keyboard(target_role))

    # 2. Входящие сообщения и старт бота
    elif upd_type in ("message_created", "bot_started"):
        if upd_type == "bot_started":
            uid = str(upd.get("user", {}).get("user_id", ""))
            text = "/start"
        else:
            msg = upd.get("message", {})
            uid = str(msg.get("sender", {}).get("user_id", ""))
            text = msg.get("body", {}).get("text", "")

        if not uid or not text:
            return

        if text.strip() == "/start":
            if uid in data["adding_wish"]:
                data["adding_wish"].remove(uid)
                save_data(data)
            if uid in data["users"]:
                my_role = data["users"][uid]
                await send_msg(session, uid, f"С возвращением, {ROLES[my_role]}! Выбери действие:", get_main_menu(my_role))
            else:
                await send_msg(
                    session, uid,
                    "Привет! Выбери, кто ты из семьи (каждую роль можно занять только один раз):",
                    get_role_keyboard(data)
                )
            return

        if uid not in data["users"]:
            await send_msg(session, uid, "Нажми /start, чтобы выбрать свою роль в семье.")
            return

        my_role = data["users"][uid]

        # Запись в вишлист
        if uid in data["adding_wish"]:
            data["wishlists"][my_role].append(text)
            data["adding_wish"].remove(uid)
            save_data(data)
            await send_msg(
                session, uid,
                f"✅ Добавлено в твой вишлист!\n\n{format_wishlist(my_role, data)}",
                get_my_wish_keyboard()
            )
            return

        # Проверка активной комнаты
        if uid not in data["active_room"]:
            await send_msg(session, uid, "Сначала выбери действие в меню:", get_main_menu(my_role))
            return

        # Пересылка остальным двоим
        target_role = data["active_room"][uid]
        forward_text = f"🎄 **[Подарок: {ROLES[target_role]}]**\n💬 **{ROLES[my_role]}**: {text}"

        for other_uid, other_role in data["users"].items():
            if other_uid != uid and other_role != target_role:
                await send_msg(session, other_uid, forward_text)

async def main():
    marker = None
    print("Бот запущен...")
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False)) as session:
        # Отключаем вебхук на всякий случай
        await api_request(session, "DELETE", "/subscriptions")
        while True:
            params = {"timeout": 30}
            if marker is not None:
                params["marker"] = marker
            res = await api_request(session, "GET", "/updates", params=params)
            if "marker" in res:
                marker = res["marker"]
            for upd in res.get("updates", []):
                asyncio.create_task(handle_update(session, upd))
            await asyncio.sleep(0.2)

if __name__ == "__main__":
    asyncio.run(main())
