# -----------------------------
# taxi_bot.py — полный код бота от А до Я для aiogram 3.x
# -----------------------------

import asyncio
import datetime
import re
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.state import State, StatesGroup
class DriverStates(StatesGroup):
    choosing_time = State()
class PreOrderStates(StatesGroup):
    choosing_datetime = State()
    choosing_departure = State()
    choosing_destination = State()

# -----------------------------
# Настройки бота
# -----------------------------
API_TOKEN = "8044145152:AAHUJtRgMhis72uaFFFK5FRtI_uiPR4ikPw"
STANDARD_PHOTO = "ico.jpg"  # Локальный файл с фото

# Настройка логирования - УБИРАЕМ СПАМ
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)
# Анимированные песочные часы - 4 кадра для плавности
# Замените строку с ANIMATED_CLOCKS на:
ANIMATED_CLOCKS = ["⏳", "⌛", "⏳", "⌛", "⏳", "⌛", "⏳", "⌛"]  # 8 кадров
# Уменьшаем спам aiogram
logging.getLogger('aiogram').setLevel(logging.WARNING)

# -----------------------------
# Инициализация бота и диспетчера
# -----------------------------
bot = Bot(token=API_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# -----------------------------
# Базы данных и сессии
# -----------------------------
users_db = {}    # user_id -> {name, role, phone, car, plate, photo_id, stats, status, message_id}
orders = {}      # order_id -> {client_id, driver_id, departure, destination, status, driver_msg_id}
pre_orders = {}  # pre_order_id -> {client_id, driver_id, datetime, departure, destination, status, driver_msg_id}

# -----------------------------
# Клавиатуры
# -----------------------------
def registration_keyboard():
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧍 Я клиент", callback_data="register_client")],
        [InlineKeyboardButton(text="🚗 Я водитель", callback_data="register_driver")]
    ])
    return kb

def main_menu_client(user_id):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚕 Заказать такси", callback_data="order_taxi")],
        [InlineKeyboardButton(text="📅 Предзаказ", callback_data="pre_order")],
        [InlineKeyboardButton(text="📋 Мои предзаказы", callback_data="my_pre_orders")],
        [InlineKeyboardButton(text="🛠️ Техподдержка", callback_data="support")]
    ])
    return kb

def main_menu_driver(user_id):
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    status = users_db[user_id].get("status", "off_line")
    if status == "on_line":
        kb.inline_keyboard.append([InlineKeyboardButton(text="🔴 Выйти с линии", callback_data="off_line")])
    else:
        kb.inline_keyboard.append([InlineKeyboardButton(text="🟢 Выйти на линию", callback_data="on_line")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="⚙️ Настройки", callback_data="settings")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🛠️ Техподдержка", callback_data="support")])
    return kb

def back_button_keyboard(step):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data=f"back_{step}")]
    ])
    return kb

def pre_order_back_keyboard(step):
    """Клавиатура для навигации в предзаказе"""
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data=f"pre_back_{step}")]
    ])
    return kb
    
def order_cancel_keyboard(order_id):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"cancel_order_{order_id}")]
    ])
    return kb

def main_menu_button_keyboard():
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="main_menu")]
    ])
    return kb

# -----------------------------
# Функция для редактирования главного сообщения
# -----------------------------
async def edit_main_message(user_id, text, reply_markup=None, photo=None):
    """Редактирует главное сообщение пользователя с проверкой на изменения"""
    try:
        if user_id in users_db and "message_id" in users_db[user_id]:
            message_id = users_db[user_id]["message_id"]
            current_text = None
            
            # Получаем текущий текст сообщения для проверки
            try:
                message = await bot.get_message(user_id, message_id)
                current_text = message.caption if message.caption else message.text
            except:
                pass
            
            # Если текст и фото одинаковые - пропускаем редактирование
            if current_text == text and photo is None:
                return
            
            if photo:
                # Если передано новое фото - редактируем медиа
                if isinstance(photo, str) and not photo.endswith(('.jpg', '.jpeg', '.png', '.ico')):
                    # Это file_id от Telegram
                    media = InputMediaPhoto(media=photo, caption=text)
                    await bot.edit_message_media(
                        chat_id=user_id,
                        message_id=message_id,
                        media=media,
                        reply_markup=reply_markup
                    )
                else:
                    # Это локальный файл
                    with open(photo, 'rb') as photo_file:
                        media = InputMediaPhoto(
                            media=types.BufferedInputFile(photo_file.read(), filename=photo),
                            caption=text
                        )
                        await bot.edit_message_media(
                            chat_id=user_id,
                            message_id=message_id,
                            media=media,
                            reply_markup=reply_markup
                        )
            else:
                # Если фото не меняется - редактируем только текст и кнопки
                await bot.edit_message_caption(
                    chat_id=user_id,
                    message_id=message_id,
                    caption=text,
                    reply_markup=reply_markup
                )
                
        else:
            # Создаем новое сообщение если нет сохраненного
            if photo:
                if isinstance(photo, str) and not photo.endswith(('.jpg', '.jpeg', '.png', '.ico')):
                    msg = await bot.send_photo(
                        chat_id=user_id,
                        photo=photo,
                        caption=text,
                        reply_markup=reply_markup
                    )
                else:
                    with open(photo, 'rb') as photo_file:
                        msg = await bot.send_photo(
                            chat_id=user_id,
                            photo=types.BufferedInputFile(photo_file.read(), filename=photo),
                            caption=text,
                            reply_markup=reply_markup
                        )
            else:
                msg = await bot.send_message(
                    chat_id=user_id,
                    text=text,
                    reply_markup=reply_markup
                )
            
            # Сохраняем ID сообщения
            if user_id not in users_db:
                users_db[user_id] = {}
            users_db[user_id]["message_id"] = msg.message_id
            
    except Exception as e:
        # Игнорируем ошибку "message is not modified"
        if "message is not modified" not in str(e):
            logger.error(f"Ошибка при редактировании сообщения: {e}")

async def animate_searching_message(client_id, order_id):
    """Анимирует сообщение о поиске водителя с крутящимися песочными часами"""
    animation_index = 0
    max_attempts = 200  # Максимум 60 секунд (200 * 0.3 сек)
    
    for attempt in range(max_attempts):
        # Проверяем, актуален ли еще заказ
        if order_id not in orders or orders[order_id]["status"] != "searching":
            break
            
        # Выбираем текущий смайлик
        current_clock = ANIMATED_CLOCKS[animation_index % len(ANIMATED_CLOCKS)]
        animation_index += 1
        
        # Обновляем сообщение
        text = f"{current_clock} Ищем свободных водителей..."
        try:
            await edit_main_message(client_id, text, order_cancel_keyboard(order_id), STANDARD_PHOTO)
        except Exception as e:
            logger.error(f"Ошибка анимации: {e}")
            break
            
        # Ждем 0.3 секунды
        await asyncio.sleep(0.3)

# -----------------------------
# /start обработчик
# -----------------------------
@dp.message(Command("start"))
async def start(msg: types.Message):
    user_id = msg.from_user.id
    
    # Удаляем сообщение пользователя
    try:
        await msg.delete()
    except:
        pass
    
    # Проверяем, зарегистрирован ли пользователь
    if user_id in users_db and "role" in users_db[user_id]:
        user = users_db[user_id]
        
        # Если пользователь в процессе регистрации, продолжаем с того же места
        if "step" in user:
            if user["step"] == "name":
                text = "✏️ Введите ваше имя:"
                await edit_main_message(user_id, text, back_button_keyboard("name"), STANDARD_PHOTO)
            elif user["step"] == "phone":
                text = f"✅ Имя: {user['name']}\n✏️ Введите номер телефона:"
                await edit_main_message(user_id, text, back_button_keyboard("phone"), STANDARD_PHOTO)
            elif user["step"] == "car":
                text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✏️ Введите марку автомобиля:"
                await edit_main_message(user_id, text, back_button_keyboard("car"), STANDARD_PHOTO)
            elif user["step"] == "plate":
                text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✅ Машина: {user['car']}\n✏️ Введите номер машины:"
                await edit_main_message(user_id, text, back_button_keyboard("plate"), STANDARD_PHOTO)
            elif user["step"] == "photo":
                text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✅ Машина: {user['car']} | {user['plate']}\n📷 Прикрепите фото автомобиля:"
                await edit_main_message(user_id, text, back_button_keyboard("photo"), STANDARD_PHOTO)
            elif user["step"] == "finished":
                if user["role"] == "client":
                    text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n\nНажмите для завершения регистрации:"
                    kb = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="✅ Завершить регистрацию", callback_data="finish_registration")],
                        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_finished")]
                    ])
                    await edit_main_message(user_id, text, kb, STANDARD_PHOTO)
                else:
                    text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✅ Машина: {user['car']} | {user['plate']}\nФото прикреплено\n\nНажмите для завершения регистрации:"
                    kb = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="✅ Завершить регистрацию", callback_data="finish_registration")],
                        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_finished")]
                    ])
                    await edit_main_message(user_id, text, kb, STANDARD_PHOTO)
        else:
            # Пользователь полностью зарегистрирован
            if user["role"] == "client":
                text = f"👋 Здравствуйте, {user['name']}\n📊 Заказы: {user['stats']}"
                await edit_main_message(user_id, text, main_menu_client(user_id), STANDARD_PHOTO)
            else:
                status_text = "На линии" if user.get("status") == "on_line" else "Не на линии"
                text = f"👋 Здравствуйте, {user['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {user['stats']}"
                await edit_main_message(user_id, text, main_menu_driver(user_id), STANDARD_PHOTO)
    else:
        # Новый пользователь
        text = "👋 Добро пожаловать! Пожалуйста, зарегистрируйтесь"
        await edit_main_message(user_id, text, registration_keyboard(), STANDARD_PHOTO)

@dp.callback_query(F.data.startswith('pre_back_'))
async def pre_order_back_handler(cb: types.CallbackQuery, state: FSMContext):
    user_id = cb.from_user.id
    step = cb.data.split('_')[-1]
    
    if step == "start":
        await state.clear()
        if user_id in users_db:
            text = f"👋 Здравствуйте, {users_db[user_id]['name']}\n📊 Заказы: {users_db[user_id]['stats']}"
            await edit_main_message(user_id, text, main_menu_client(user_id), STANDARD_PHOTO)
    
    elif step == "datetime":
        await state.set_state(PreOrderStates.choosing_datetime)
        text = "📅 Введите дату и время подачи авто (например: 25.12.2024 14:30):"
        await edit_main_message(user_id, text, pre_order_back_keyboard("start"), STANDARD_PHOTO)
    
    elif step == "departure":
        await state.set_state(PreOrderStates.choosing_departure)
        text = f"✅ Время: {users_db[user_id]['pre_datetime']}\n✏️ Введите адрес отправления или отправьте геолокацию:"
        await edit_main_message(user_id, text, pre_order_back_keyboard("datetime"), STANDARD_PHOTO)
    
    elif step == "destination":
        await state.set_state(PreOrderStates.choosing_destination)
        text = f"✅ Время: {users_db[user_id]['pre_datetime']}\n✅ Отправление: {users_db[user_id]['pre_departure']}\n✏️ Введите адрес назначения или отправьте геолокацию:"
        await edit_main_message(user_id, text, pre_order_back_keyboard("departure"), STANDARD_PHOTO)
    
    await cb.answer()
# -----------------------------
# Обработка кнопки "Назад"
# -----------------------------
@dp.callback_query(F.data.startswith('back_'))
async def back_handler(cb: types.CallbackQuery):
    user_id = cb.from_user.id
    step = cb.data.split('_')[1]
    
    if user_id not in users_db:
        await cb.answer("❌ Ошибка")
        return
    
    user = users_db[user_id]
    
    if step == "name":
        # Вернуться к выбору роли
        await edit_main_message(user_id, "👋 Добро пожаловать! Пожалуйста, зарегистрируйтесь", registration_keyboard(), STANDARD_PHOTO)
        # Сбросить данные регистрации
        users_db[user_id] = {}
    
    elif step == "phone":
        user["step"] = "name"
        await edit_main_message(user_id, "✏️ Введите ваше имя:", back_button_keyboard("name"), STANDARD_PHOTO)
    
    elif step == "car":
        user["step"] = "phone"
        text = f"✅ Имя: {user['name']}\n✏️ Введите номер телефона:"
        await edit_main_message(user_id, text, back_button_keyboard("phone"), STANDARD_PHOTO)
    
    elif step == "plate":
        user["step"] = "car"
        text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✏️ Введите марку автомобиля:"
        await edit_main_message(user_id, text, back_button_keyboard("car"), STANDARD_PHOTO)
    
    elif step == "photo":
        user["step"] = "plate"
        text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✅ Машина: {user['car']}\n✏️ Введите номер машины:"
        await edit_main_message(user_id, text, back_button_keyboard("plate"), STANDARD_PHOTO)
    
    elif step == "finished":
        if user["role"] == "client":
            user["step"] = "phone"
            text = f"✅ Имя: {user['name']}\n✏️ Введите номер телефона:"
            await edit_main_message(user_id, text, back_button_keyboard("phone"), STANDARD_PHOTO)
        else:
            user["step"] = "photo"
            text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✅ Машина: {user['car']} | {user['plate']}\n📷 Прикрепите фото автомобиля:"
            await edit_main_message(user_id, text, back_button_keyboard("photo"), STANDARD_PHOTO)
    
    # ДОБАВЬ этот новый блок для обработки кнопок "Назад" при заказе такси
    elif step == "start":
        # Вернуться в главное меню при заказе такси
        if user["role"] == "client":
            text = f"👋 Здравствуйте, {user['name']}\n📊 Заказы: {user['stats']}"
            await edit_main_message(user_id, text, main_menu_client(user_id), STANDARD_PHOTO)
        else:
            status_text = "На линии" if user.get("status") == "on_line" else "Не на линии"
            text = f"👋 Здравствуйте, {user['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {user['stats']}"
            await edit_main_message(user_id, text, main_menu_driver(user_id), STANDARD_PHOTO)
        # Очищаем временные данные заказа
        if "order_step" in user:
            del user["order_step"]
        if "departure" in user:
            del user["departure"]
        if "destination" in user:
            del user["destination"]
    
    elif step == "departure":
        user["order_step"] = "departure"
        text = "✏️ Введите адрес отправления или отправьте геолокацию:"
        await edit_main_message(user_id, text, back_button_keyboard("start"), STANDARD_PHOTO)
    
    elif step == "destination":
        user["order_step"] = "destination"
        departure_text = user.get("departure", "")
        text = f"✅ Адрес отправления: {departure_text}\n✏️ Введите адрес назначения или отправьте геолокацию:"
        await edit_main_message(user_id, text, back_button_keyboard("departure"), STANDARD_PHOTO)
    
    await cb.answer()

# -----------------------------
# Начало регистрации
# -----------------------------
@dp.callback_query(F.data.startswith('register_'))
async def start_registration(cb: types.CallbackQuery):
    user_id = cb.from_user.id
    
    # Проверяем, не зарегистрирован ли пользователь уже
    if user_id in users_db and "role" in users_db[user_id] and "step" not in users_db[user_id]:
        await cb.answer("❌ Вы уже зарегистрированы!")
        return
    
    role = "client" if cb.data == "register_client" else "driver"
    
    # Инициализируем или обновляем пользователя в базе
    if user_id not in users_db:
        users_db[user_id] = {}
    
    users_db[user_id].update({
        "role": role,
        "step": "name",
        "name": "",
        "phone": "",
        "car": "",
        "plate": "",
        "photo_id": "",
        "stats": 0,
        "status": "off_line",
        "message_id": cb.message.message_id  # Сохраняем ID сообщения
    })
    
    await cb.answer()
    await edit_main_message(user_id, "✏️ Введите ваше имя:", back_button_keyboard("name"), STANDARD_PHOTO)

# -----------------------------
# Обработка ВСЕХ текстовых сообщений
# -----------------------------
@dp.message(F.content_type.in_({'text'}))
async def handle_all_text_messages(msg: types.Message, state: FSMContext):
    user_id = msg.from_user.id
    
    # Удаляем сообщение пользователя
    try:
        await msg.delete()
    except:
        pass
    
    # Проверяем, зарегистрирован ли пользователь
    if user_id not in users_db:
        return
    
    user = users_db[user_id]
    current_state = await state.get_state()
    
    # 1. Обработка предзаказа
    if current_state == PreOrderStates.choosing_datetime:
        # ВАЛИДАЦИЯ ДАТЫ И ВРЕМЕНИ
        try:
            order_dt = datetime.datetime.strptime(msg.text, "%d.%m.%Y %H:%M")
            now = datetime.datetime.now()

            if order_dt < now:
                raise ValueError("Дата в прошлом")

            if (order_dt - now).total_seconds() < 15 * 60:
                raise ValueError("Слишком скоро")

        except ValueError as e:
            error_msg = "❌ Неверный формат или дата. Используйте ДД.ММ.ГГГГ ЧЧ:ММ (например: 25.12.2024 14:30)."
            if "прошлом" in str(e):
                error_msg = "❌ Нельзя выбрать дату в прошлом."
            if "скоро" in str(e):
                error_msg = "❌ Для подачи меньше чем через 15 минут используйте обычный заказ."

            await edit_main_message(user_id, error_msg, pre_order_back_keyboard("start"), STANDARD_PHOTO)
            return

        users_db[user_id]["pre_datetime"] = msg.text
        await state.set_state(PreOrderStates.choosing_departure)
        text = f"✅ Время: {msg.text}\n✏️ Введите адрес отправления или отправьте геолокацию:"
        await edit_main_message(user_id, text, pre_order_back_keyboard("datetime"), STANDARD_PHOTO)

    elif current_state == PreOrderStates.choosing_departure:
        # ВАЛИДАЦИЯ АДРЕСА (минимальная длина)
        if len(msg.text.strip()) < 3:
            text = f"❌ Адрес слишком короткий.\n✅ Время: {user['pre_datetime']}\n✏️ Введите адрес отправления или отправьте геолокацию:"
            await edit_main_message(user_id, text, pre_order_back_keyboard("datetime"), STANDARD_PHOTO)
            return

        users_db[user_id]["pre_departure"] = msg.text
        users_db[user_id]["pre_departure_type"] = "text"
        await state.set_state(PreOrderStates.choosing_destination)
        text = f"✅ Время: {user['pre_datetime']}\n✅ Отправление: {msg.text}\n✏️ Введите адрес назначения или отправьте геолокацию:"
        await edit_main_message(user_id, text, pre_order_back_keyboard("departure"), STANDARD_PHOTO)

    elif current_state == PreOrderStates.choosing_destination:
        # ВАЛИДАЦИЯ АДРЕСА (минимальная длина)
        if len(msg.text.strip()) < 3:
            text = f"❌ Адрес слишком короткий.\n✅ Время: {user['pre_datetime']}\n✅ Отправление: {user['pre_departure']}\n✏️ Введите адрес назначения или отправьте геолокацию:"
            await edit_main_message(user_id, text, pre_order_back_keyboard("departure"), STANDARD_PHOTO)
            return

        users_db[user_id]["pre_destination"] = msg.text
        users_db[user_id]["pre_destination_type"] = "text"
        
        # Показываем подтверждение предзаказа
        text = (f"📋 <b>Проверьте данные предзаказа:</b>\n\n"
                f"⏰ <b>Время:</b> {user['pre_datetime']}\n"
                f"📍 <b>Откуда:</b> {user['pre_departure']}\n"
                f"🎯 <b>Куда:</b> {msg.text}")
        
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Подтвердить предзаказ", callback_data="confirm_pre_order")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="pre_back_destination")]
        ])
        
        await edit_main_message(user_id, text, kb, STANDARD_PHOTO)

    # 2. Обработка регистрации
    elif "step" in user:
        if user["step"] == "name":
            # ВАЛИДАЦИЯ ИМЕНИ
            formatted_name = msg.text.strip().capitalize()
            if len(formatted_name) < 2:
                text = "❌ Имя слишком короткое. Введите ваше имя:"
                await edit_main_message(user_id, text, back_button_keyboard("name"), STANDARD_PHOTO)
                return

            user["name"] = formatted_name
            user["step"] = "phone"
            text = f"✅ Имя: {user['name']}\n✏️ Введите номер телефона:"
            await edit_main_message(user_id, text, back_button_keyboard("phone"), STANDARD_PHOTO)

        elif user["step"] == "phone":
            # ВАЛИДАЦИЯ ТЕЛЕФОНА
            raw_phone = ''.join(filter(str.isdigit, msg.text))
            if not raw_phone.startswith(('7', '8')) or len(raw_phone) != 11:
                text = f"❌ Неверный формат номера. Введите 11 цифр, начиная с 7 или 8.\n\n✅ Имя: {user['name']}\n✏️ Введите номер телефона:"
                await edit_main_message(user_id, text, back_button_keyboard("phone"), STANDARD_PHOTO)
                return

            formatted_phone = f"+7 ({raw_phone[1:4]}) {raw_phone[4:7]}-{raw_phone[7:9]}-{raw_phone[9:]}"
            user["phone"] = formatted_phone
            if user["role"] == "client":
                user["step"] = "finished"
                text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n\nНажмите для завершения регистрации:"
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="✅ Завершить регистрацию", callback_data="finish_registration")],
                    [InlineKeyboardButton(text="◀️ Назад", callback_data="back_finished")]
                ])
                await edit_main_message(user_id, text, kb, STANDARD_PHOTO)
            else:
                user["step"] = "car"
                text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✏️ Введите марку автомобиля:"
                await edit_main_message(user_id, text, back_button_keyboard("car"), STANDARD_PHOTO)

        elif user["step"] == "car":
            # ВАЛИДАЦИЯ МАРКИ АВТО
            user["car"] = msg.text.strip().capitalize()
            user["step"] = "plate"
            text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✅ Машина: {user['car']}\n✏️ Введите номер машины:"
            await edit_main_message(user_id, text, back_button_keyboard("plate"), STANDARD_PHOTO)

        elif user["step"] == "plate":
            # ВАЛИДАЦИЯ ГОСНОМЕРА
            plate_text = msg.text.upper().replace(" ", "")
            if not re.match(r'^[А-Я][0-9]{3}[А-Я]{2}[0-9]{2,3}$', plate_text):
                text = f"❌ Неверный формат госномера. Пример: <code>A777AA77</code> или <code>A777AA777</code>\n\n✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✅ Машина: {user['car']}\n✏️ Введите номер машины:"
                await edit_main_message(user_id, text, back_button_keyboard("plate"), STANDARD_PHOTO)
                return

            user["plate"] = plate_text
            user["step"] = "photo"
            text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✅ Машина: {user['car']} | {user['plate']}\n📷 Прикрепите фото автомобиля:"
            await edit_main_message(user_id, text, back_button_keyboard("photo"), STANDARD_PHOTO)
    
    # 3. Обработка заказа такси
    elif user.get("role") == "client" and "order_step" in user:
        if user["order_step"] == "departure":
            # ВАЛИДАЦИЯ АДРЕСА (минимальная длина)
            if len(msg.text.strip()) < 3:
                text = "❌ Адрес слишком короткий.\n✏️ Введите адрес отправления или отправьте геолокацию:"
                await edit_main_message(user_id, text, back_button_keyboard("start"), STANDARD_PHOTO)
                return

            user["departure"] = msg.text
            user["departure_type"] = "text"
            user["order_step"] = "destination"
            text = f"✅ Адрес отправления: {user['departure']}\n✏️ Введите адрес назначения или отправьте геолокацию:"
            await edit_main_message(user_id, text, back_button_keyboard("departure"), STANDARD_PHOTO)
        
        elif user["order_step"] == "destination":
            # ВАЛИДАЦИА АДРЕСА (минимальная длина)
            if len(msg.text.strip()) < 3:
                text = f"❌ Адрес слишком короткий.\n✅ Адрес отправления: {user['departure']}\n✏️ Введите адрес назначения или отправьте геолокацию:"
                await edit_main_message(user_id, text, back_button_keyboard("departure"), STANDARD_PHOTO)
                return

            user["destination"] = msg.text
            user["destination_type"] = "text"
            user["order_step"] = "confirm"
            text = f"✅ Адрес отправления: {user['departure']}\n✅ Адрес назначения: {user['destination']}"
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Оформить заказ", callback_data="confirm_order")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data="back_destination")]
            ])
            await edit_main_message(user_id, text, kb, STANDARD_PHOTO)

@dp.callback_query(F.data == 'confirm_pre_order')
async def confirm_pre_order(cb: types.CallbackQuery, state: FSMContext):
    user_id = cb.from_user.id
    
    if user_id not in users_db or "pre_datetime" not in users_db[user_id]:
        await cb.answer("❌ Ошибка данных предзаказа")
        return
    
    user = users_db[user_id]
    
    # Создаем предзаказ
    pre_order_id = len(pre_orders) + 1
    pre_orders[pre_order_id] = {
        "client_id": user_id,
        "driver_id": None,
        "datetime": user["pre_datetime"],
        "departure": user["pre_departure"],
        "destination": user["pre_destination"],
        "departure_type": user.get("pre_departure_type", "text"),
        "destination_type": user.get("pre_destination_type", "text"),
        "status": "searching",
        "driver_msg_id": {}
    }
    
    # Очищаем временные данные
    del user["pre_datetime"]
    del user["pre_departure"]
    del user["pre_destination"]
    if "pre_departure_type" in user:
        del user["pre_departure_type"]
    if "pre_destination_type" in user:
        del user["pre_destination_type"]
    
    await state.clear()
    await cb.answer("✅ Предзаказ создан! Ожидайте водителя")

    # Обновляем меню клиента
    text = (f"👋 Здравствуйте, {user['name']}\n"
            f"📊 Заказы: {user['stats']}\n\n"
            f"🚨 1 предзаказ на {pre_orders[pre_order_id]['datetime']}")
    await edit_main_message(user_id, text, main_menu_client(user_id), STANDARD_PHOTO)
    
    # Рассылаем предзаказ всем онлайн-водителям
    online_drivers = [uid for uid, user_data in users_db.items() 
                     if user_data.get("role") == "driver" and user_data.get("status") == "on_line"]

    for driver_id in online_drivers:
        try:
            client = users_db[user_id]
            departure_text = pre_orders[pre_order_id]["departure"]
            if pre_orders[pre_order_id]["departure_type"] == "location":
                coords = departure_text.split(": ")[1]
                departure_text = f'<a href="https://www.google.com/maps?q={coords}">{departure_text}</a>'
            
            destination_text = pre_orders[pre_order_id]["destination"]
            if pre_orders[pre_order_id]["destination_type"] == "location":
                coords = destination_text.split(": ")[1]
                destination_text = f'<a href="https://www.google.com/maps?q={coords}">{destination_text}</a>'
            
            order_text = (f"🚕 <b>НОВЫЙ ПРЕДЗАКАЗ!</b>\n\n"
                         f"⏰ <b>Время подачи:</b> {pre_orders[pre_order_id]['datetime']}\n"
                         f"👤 <b>Клиент:</b> <a href='tg://user?id={user_id}'>{client['name']}</a>\n"
                         f"📞 <b>Телефон:</b> <code>{client['phone']}</code>\n"
                         f"📍 <b>Откуда:</b> {departure_text}\n"
                         f"🎯 <b>Куда:</b> {destination_text}")
            
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Принять предзаказ", callback_data=f"accept_pre_order_{pre_order_id}")]
            ])
            
            msg = await bot.send_message(driver_id, order_text, reply_markup=kb)
            pre_orders[pre_order_id]["driver_msg_id"][driver_id] = msg.message_id
            
        except Exception as e:
            logger.error(f"Ошибка отправки предзаказа водителю {driver_id}: {e}")
# -----------------------------
# Обработка геолокации
# -----------------------------
@dp.message(F.content_type.in_({'location'}))
async def location_handler(msg: types.Message, state: FSMContext):
    
    # Удаляем сообщение пользователя
    try:
        await msg.delete()
    except:
        pass
    
    if user_id not in users_db:
        return
    
    user = users_db[user_id]
    current_state = await state.get_state()
    
    # Обработка геолокации для предзаказа
    if current_state == PreOrderStates.choosing_departure:
        location = msg.location
        location_text = f"📍 Геолокация: {location.latitude}, {location.longitude}"
        users_db[user_id]["pre_departure"] = location_text
        users_db[user_id]["pre_departure_type"] = "location"
        await state.set_state(PreOrderStates.choosing_destination)
        text = f"✅ Время: {user['pre_datetime']}\n✅ Отправление: Геолокация\n✏️ Введите адрес назначения или отправьте геолокацию:"
        await edit_main_message(user_id, text, pre_order_back_keyboard("departure"), STANDARD_PHOTO)

    elif current_state == PreOrderStates.choosing_destination:
        location = msg.location
        location_text = f"📍 Геолокация: {location.latitude}, {location.longitude}"
        users_db[user_id]["pre_destination"] = location_text
        users_db[user_id]["pre_destination_type"] = "location"
        
        # Показываем подтверждение предзаказа
        text = (f"📋 <b>Проверьте данные предзаказа:</b>\n\n"
                f"⏰ <b>Время:</b> {user['pre_datetime']}\n"
                f"📍 <b>Откуда:</b> Геолокация\n"
                f"🎯 <b>Куда:</b> Геолокация")
        
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Подтвердить предзаказ", callback_data="confirm_pre_order")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="pre_back_destination")]
        ])
        
        await edit_main_message(user_id, text, kb, STANDARD_PHOTO)
    
    # Обработка геолокации для обычного заказа
    elif "order_step" in user:
        location = msg.location
        location_text = f"📍 Геолокация: {location.latitude}, {location.longitude}"
        
        if user["order_step"] == "departure":
            user["departure"] = location_text
            user["departure_type"] = "location"
            user["order_step"] = "destination"
            text = f"✅ Адрес отправления: Геолокация\n✏️ Введите адрес назначения или отправьте геолокацию:"
            await edit_main_message(user_id, text, back_button_keyboard("departure"), STANDARD_PHOTO)
        
        elif user["order_step"] == "destination":
            user["destination"] = location_text
            user["destination_type"] = "location"
            user["order_step"] = "confirm"
            text = f"✅ Адрес отправления: Геолокация\n✅ Адрес назначения: Геолокация"
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Оформить заказ", callback_data="confirm_order")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data="back_destination")]
            ])
            await edit_main_message(user_id, text, kb, STANDARD_PHOTO)
# -----------------------------
# Предзаказ
# -----------------------------
@dp.callback_query(F.data == 'pre_order')
async def start_pre_order(cb: types.CallbackQuery, state: FSMContext):
    user_id = cb.from_user.id
    
    if user_id not in users_db or users_db[user_id].get("role") != "client":
        await cb.answer("❌ Доступно только для клиентов")
        return
        
    await state.set_state(PreOrderStates.choosing_datetime)
    await cb.answer()
    text = "📅 Введите дату и время подачи авто (например: 25.12.2025 14:30):"
    await edit_main_message(user_id, text, pre_order_back_keyboard("start"), STANDARD_PHOTO)
# -----------------------------
# Главное меню
# -----------------------------
@dp.callback_query(F.data == 'my_pre_orders')
async def my_pre_orders(cb: types.CallbackQuery):
    user_id = cb.from_user.id
    
    if user_id not in users_db or users_db[user_id].get("role") != "client":
        await cb.answer("❌ Доступно только для клиентов")
        return
    
    # Ищем активные предзаказы клиента
    active_pre_orders = []
    for pre_order_id, pre_order_data in pre_orders.items():
        if pre_order_data["client_id"] == user_id and pre_order_data["status"] in ["searching", "accepted"]:
            active_pre_orders.append((pre_order_id, pre_order_data))
    
    if not active_pre_orders:
        await cb.answer("❌ У вас нет активных предзаказов")
        return
    
    # Показываем первый активный предзаказ
    pre_order_id, pre_order = active_pre_orders[0]
    
    text = (f"📅 <b>Ваш предзаказ:</b>\n\n"
            f"⏰ <b>Время:</b> {pre_order['datetime']}\n"
            f"📍 <b>Откуда:</b> {pre_order['departure']}\n"
            f"🎯 <b>Куда:</b> {pre_order['destination']}\n"
            f"📊 <b>Статус:</b> {'Поиск водителя' if pre_order['status'] == 'searching' else 'Принят водителем'}")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад в меню", callback_data="main_menu")]
    ])
    
    await edit_main_message(user_id, text, kb, STANDARD_PHOTO)
    await cb.answer()
# -----------------------------
# Фото машины
# -----------------------------
@dp.message(F.content_type.in_({'photo'}))
async def photo_handler(msg: types.Message):
    user_id = msg.from_user.id
    
    # Удаляем сообщение пользователя
    try:
        await msg.delete()
    except:
        pass
    
    # Проверяем, находится ли пользователь в процессе регистрации и ожидает фото
    if user_id not in users_db or users_db[user_id].get("step") != "photo":
        return
    
    user = users_db[user_id]
    user["photo_id"] = msg.photo[-1].file_id
    user["step"] = "finished"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Завершить регистрацию", callback_data="finish_registration")]
    ])
    text = f"✅ Имя: {user['name']}\n✅ Телефон: {user['phone']}\n✅ Машина: {user['car']} | {user['plate']}\nФото прикреплено\nНажмите для завершения регистрации:"
    await edit_main_message(user_id, text, kb, STANDARD_PHOTO)

# -----------------------------
# Завершение регистрации
# -----------------------------
@dp.callback_query(F.data == 'finish_registration')
async def finish_registration(cb: types.CallbackQuery):
    user_id = cb.from_user.id
    user = users_db[user_id]
    
    # Убираем временные поля
    if "step" in user:
        del user["step"]
    
    await cb.answer("✅ Регистрация завершена")
    
    if user["role"] == "client":
        text = f"👋 Здравствуйте, {user['name']}\n📊 Заказы: {user['stats']}"
        await edit_main_message(user_id, text, main_menu_client(user_id), STANDARD_PHOTO)
    else:
        text = f"👋 Здравствуйте, {user['name']}\n🔴 Статус: Не на линии\n📊 Выполнено: {user['stats']}"
        await edit_main_message(user_id, text, main_menu_driver(user_id), STANDARD_PHOTO)

# -----------------------------
# Заказ такси клиентом
# -----------------------------
@dp.callback_query(F.data == 'order_taxi')
async def order_taxi(cb: types.CallbackQuery):
    user_id = cb.from_user.id
    
    # Проверяем, что пользователь зарегистрирован как клиент
    if user_id not in users_db or users_db[user_id].get("role") != "client":
        await cb.answer("❌ Доступно только для клиентов")
        return
        
    users_db[user_id]["order_step"] = "departure"
    await cb.answer()
    text = "✏️ Введите адрес отправления или отправьте геолокацию:"
    await edit_main_message(user_id, text, back_button_keyboard("start"), STANDARD_PHOTO)
    
# -----------------------------
# Подтверждение заказа клиентом
# -----------------------------
@dp.callback_query(F.data == 'confirm_order')
async def confirm_order(cb: types.CallbackQuery):
    user_id = cb.from_user.id
    
    if user_id not in users_db or users_db[user_id].get("role") != "client":
        await cb.answer("❌ Доступно только для клиентов")
        return
        
    if "departure" not in users_db[user_id] or "destination" not in users_db[user_id]:
        await cb.answer("❌ Ошибка данных заказа")
        return
    
    # Создаем заказ
    order_id = len(orders) + 1
    orders[order_id] = {
        "client_id": user_id,
        "driver_id": None,
        "departure": users_db[user_id]["departure"],
        "destination": users_db[user_id]["destination"],
        "departure_type": users_db[user_id].get("departure_type", "text"),
        "destination_type": users_db[user_id].get("destination_type", "text"),
        "status": "searching",
        "driver_msg_id": {},
        "animation_task": None
    }
    
    # Очищаем временные данные
    del users_db[user_id]["order_step"]
    del users_db[user_id]["departure"]
    del users_db[user_id]["destination"]
    if "departure_type" in users_db[user_id]:
        del users_db[user_id]["departure_type"]
    if "destination_type" in users_db[user_id]:
        del users_db[user_id]["destination_type"]
    
    await cb.answer("✅ Заказ оформлен! Ищем водителя...")

    # Обновляем меню клиента
    text = f"⏳ Ищем свободных водителей..."
    await edit_main_message(user_id, text, order_cancel_keyboard(order_id), STANDARD_PHOTO)
    
    # Запускаем анимацию поиска
    orders[order_id]["animation_task"] = asyncio.create_task(
        animate_searching_message(user_id, order_id)
    )
    
    # ✅ РАССЫЛАЕМ ЗАКАЗ ВСЕМ ОНЛАЙН-ВОДИТЕЛЯМ
    online_drivers = [uid for uid, user_data in users_db.items() 
                     if user_data.get("role") == "driver" and user_data.get("status") == "on_line"]

    for driver_id in online_drivers:
        try:
            client = users_db[user_id]
            departure_text = orders[order_id]["departure"]
            if orders[order_id]["departure_type"] == "location":
                coords = departure_text.split(": ")[1]
                departure_text = f'<a href="https://www.google.com/maps?q={coords}">{departure_text}</a>'
            
            destination_text = orders[order_id]["destination"]
            if orders[order_id]["destination_type"] == "location":
                coords = destination_text.split(": ")[1]
                destination_text = f'<a href="https://www.google.com/maps?q={coords}">{destination_text}</a>'
            
            order_text = (f"🚕 <b>НОВЫЙ ЗАКАЗ</b>\n\n"
                         f"👤 <b>Клиент:</b> <a href='tg://user?id={user_id}'>{client['name']}</a>\n"
                         f"📞 <b>Телефон:</b> <code>{client['phone']}</code>\n"
                         f"📍 <b>Откуда:</b> {departure_text}\n"
                         f"🎯 <b>Куда:</b> {destination_text}")
            
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Принять заказ", callback_data=f"accept_order_{order_id}")]
            ])
            
            msg = await bot.send_message(driver_id, order_text, reply_markup=kb)
            orders[order_id]["driver_msg_id"][driver_id] = msg.message_id
            
        except Exception as e:
            logger.error(f"Ошибка отправки заказа водителю {driver_id}: {e}")

@dp.callback_query(F.data.startswith('accept_pre_order_'))
async def accept_pre_order(cb: types.CallbackQuery):
    driver_id = cb.from_user.id
    pre_order_id = int(cb.data.split('_')[-1])
    
    if pre_order_id not in pre_orders:
        await cb.answer("❌ Предзаказ не найден")
        return
        
    if pre_orders[pre_order_id]["driver_id"] is not None:
        await cb.answer("❌ Предзаказ уже принят другим водителем")
        return

    # Удаляем сообщение с предзаказом
    try:
        await cb.message.delete()
    except Exception as e:
        logger.error(f"Ошибка удаления сообщения: {e}")

    # Сохраняем водителя за предзаказом
    pre_orders[pre_order_id]["driver_id"] = driver_id
    pre_orders[pre_order_id]["status"] = "accepted"
    
    client_id = pre_orders[pre_order_id]["client_id"]
    datetime_str = pre_orders[pre_order_id]["datetime"]

    # Обновляем главное меню водителя
    driver = users_db[driver_id]
    status_text = "На линии" if driver.get("status") == "on_line" else "Не на линии"
    text = (f"👋 Здравствуйте, {driver['name']}\n"
            f"🔴 Статус: {status_text}\n"
            f"📊 Выполнено: {driver['stats']}\n\n"
            f"📅 <b>У вас 1 предзаказ на {datetime_str}</b>")

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    if driver.get("status") == "on_line":
        kb.inline_keyboard.append([InlineKeyboardButton(text="🔴 Выйти с линии", callback_data="off_line")])
    else:
        kb.inline_keyboard.append([InlineKeyboardButton(text="🟢 Выйти на линию", callback_data="on_line")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="📋 Открыть предзаказ", callback_data=f"open_pre_order_{pre_order_id}")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="⚙️ Настройки", callback_data="settings")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🛠️ Техподдержка", callback_data="support")])

    await edit_main_message(driver_id, text, kb, STANDARD_PHOTO)
    
    # Обновляем сообщение клиента
    if client_id in users_db:
        try:
            driver = users_db[driver_id]
            caption_client = (f"✅ Ваш предзаказ принят! К вам приедет:\n\n"
                            f"👤 <a href='tg://user?id={driver_id}'>{driver['name']}</a>\n"
                            f"📞 <code>{driver['phone']}</code>\n"
                            f"🚗 на {driver['car']} • {driver['plate']}\n"
                            f"⏰ <b>Время подачи:</b> {datetime_str}\n\n"
                            f"📍 Ожидайте водителя в указанное время")
            
            kb_client = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="main_menu")]
            ])
            
            driver_photo_id = users_db[driver_id].get("photo_id", STANDARD_PHOTO)
            await edit_main_message(client_id, caption_client, kb_client, driver_photo_id)
            
        except Exception as e:
            logger.error(f"Ошибка редактирования сообщения клиенту {client_id}: {e}")

    # Удаляем уведомления у других водителей
    for uid, msg_id in pre_orders[pre_order_id]["driver_msg_id"].items():
        if uid != driver_id:
            try:
                await bot.delete_message(uid, msg_id)
            except Exception as e:
                logger.error(f"Ошибка удаления уведомления у водителя {uid}: {e}")
    
    await cb.answer("✅ Предзаказ принят!")
# -----------------------------
# Водитель принимает заказ (выбор времени)
# -----------------------------
@dp.callback_query(F.data.startswith('accept_order_'))
async def accept_order(cb: types.CallbackQuery, state: FSMContext):
    driver_id = cb.from_user.id
    order_id = int(cb.data.split('_')[-1])
    
    # Останавливаем анимацию поиска
    if order_id in orders and orders[order_id].get("animation_task"):
        orders[order_id]["animation_task"].cancel()
    
    if order_id not in orders:
        await cb.answer("❌ Заказ не найден")
        return
        
    if orders[order_id]["driver_id"] is not None:
        await cb.answer("❌ Заказ уже принят другим водителем")
        return

    # Удаляем сообщение с заказом
    try:
        await cb.message.delete()
    except Exception as e:
        logger.error(f"Ошибка удаления сообщения: {e}")

    # Сохраняем данные о заказе для выбора времени
    await state.update_data(order_id=order_id, driver_id=driver_id)
    
    # Предлагаем выбрать время прибытия в основном интерфейсе
    time_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏱ 3 минуты", callback_data="time_3")],
        [InlineKeyboardButton(text="⏱ 5 минут", callback_data="time_5")],
        [InlineKeyboardButton(text="⏱ 7 минут", callback_data="time_7")],
        [InlineKeyboardButton(text="⏱ 10 минут", callback_data="time_10")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"cancel_time_selection")]
    ])
    
    # Обновляем главное сообщение водителя с выбором времени
    text = "⏱ Выберите время прибытия к клиенту:"
    await edit_main_message(driver_id, text, time_keyboard, STANDARD_PHOTO)
    
    await state.set_state(DriverStates.choosing_time)
    await cb.answer("✅ Заказ принят! Выберите время прибытия")

# -----------------------------
# Обработка отмены выбора времени
# -----------------------------
@dp.callback_query(F.data == 'cancel_time_selection')
async def cancel_time_selection(cb: types.CallbackQuery, state: FSMContext):
    driver_id = cb.from_user.id
    
    # Возвращаем водителя в главное меню
    driver = users_db[driver_id]
    status_text = "На линии" if driver.get("status") == "on_line" else "Не на линии"
    text = f"👋 Здравствуйте, {driver['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {driver['stats']}"
    await edit_main_message(driver_id, text, main_menu_driver(driver_id), STANDARD_PHOTO)
    
    await state.clear()
    await cb.answer("❌ Выбор времени отменен")

# -----------------------------
# Обработка выбора времени прибытия
# -----------------------------
@dp.callback_query(F.data.startswith('time_'))
async def handle_time_selection(cb: types.CallbackQuery, state: FSMContext):
    driver_id = cb.from_user.id
    time_minutes = int(cb.data.split('_')[1])
    
    # Получаем данные из состояния
    data = await state.get_data()
    order_id = data.get('order_id')
    
    if not order_id or order_id not in orders:
        await cb.answer("❌ Ошибка: заказ не найден")
        await state.clear()
        return
    
    # Сохраняем время прибытия в заказе
    orders[order_id]["arrival_time"] = time_minutes
    orders[order_id]["driver_id"] = driver_id
    orders[order_id]["status"] = "accepted"
    
    client_id = orders[order_id]["client_id"]
    departure = orders[order_id]["departure"]
    destination = orders[order_id]["destination"]

    # Обновляем сообщение водителя с информацией о заказе
    kb_driver = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚗 На месте", callback_data=f"on_place_{order_id}")],
        [InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"cancel_order_{order_id}")]
    ])

    # Форматируем адреса
    departure_text = departure
    if orders[order_id]["departure_type"] == "location":
        coords = departure.split(": ")[1]
        departure_text = f'<a href="https://www.google.com/maps?q={coords}">{departure}</a>'
    
    destination_text = destination
    if orders[order_id]["destination_type"] == "location":
        coords = destination.split(": ")[1]
        destination_text = f'<a href="https://www.google.com/maps?q={coords}">{destination}</a>'

    caption_driver = (f"📍 <b>Текущий заказ:</b>\n"
                      f"👤 <b>Клиент:</b> <a href='tg://user?id={client_id}'>{users_db[client_id]['name']}</a>\n"
                      f"📞 <b>Телефон:</b> <code>{users_db[client_id]['phone']}</code>\n"
                      f"🚗 <b>Откуда:</b> {departure_text}\n"
                      f"🎯 <b>Куда:</b> {destination_text}\n"
                      f"⏱ <b>Вы указали:</b> прибытие через {time_minutes} мин")
    
    await edit_main_message(driver_id, caption_driver, kb_driver, STANDARD_PHOTO)
    
    # Обновляем сообщение клиента
    if client_id in users_db:
        try:
            driver = users_db[driver_id]
            caption_client = (f"✅ Ваш заказ принят! К вам едет:\n\n"
                            f"👤 <a href='tg://user?id={driver_id}'>{driver['name']}</a>\n"
                            f"📞 <code>{driver['phone']}</code>\n"
                            f"🚗 на {driver['car']} • {driver['plate']}\n"
                            f"⏱ <b>Приедет через:</b> {time_minutes} минут\n\n"
                            f"📍 Ожидайте прибытия водителя")
            
            kb_client = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"cancel_order_{order_id}")]
            ])
            
            driver_photo_id = users_db[driver_id].get("photo_id", STANDARD_PHOTO)
            await edit_main_message(client_id, caption_client, kb_client, driver_photo_id)
            
        except Exception as e:
            logger.error(f"Ошибка редактирования сообщения клиенту {client_id}: {e}")

    # Удаляем уведомления у других водителей
    for uid, msg_id in orders[order_id]["driver_msg_id"].items():
        if uid != driver_id:
            try:
                await bot.delete_message(uid, msg_id)
            except Exception as e:
                logger.error(f"Ошибка удаления уведомления у водителя {uid}: {e}")
    
    await state.clear()
    await cb.answer(f"✅ Вы выбрали {time_minutes} минут")

# -----------------------------
# Обработка выбора времени прибытия
# -----------------------------
# -----------------------------
# Обработка выбора времени прибытия
# -----------------------------
@dp.callback_query(F.data.startswith('time_'))
async def handle_time_selection(cb: types.CallbackQuery, state: FSMContext):
    driver_id = cb.from_user.id
    time_minutes = int(cb.data.split('_')[1])
    
    # Получаем данные из состояния
    data = await state.get_data()
    order_id = data.get('order_id')
    
    if not order_id or order_id not in orders:
        await cb.answer("❌ Ошибка: заказ не найден")
        await state.clear()
        return
    
    # Сохраняем время прибытия в заказе
    orders[order_id]["arrival_time"] = time_minutes
    orders[order_id]["driver_id"] = driver_id
    orders[order_id]["status"] = "accepted"
    
    client_id = orders[order_id]["client_id"]
    departure = orders[order_id]["departure"]
    destination = orders[order_id]["destination"]

    # Обновляем сообщение водителя
    kb_driver = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚗 На месте", callback_data=f"on_place_{order_id}")],
        [InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"cancel_order_{order_id}")]
    ])

    # Форматируем адреса
    departure_text = departure
    if orders[order_id]["departure_type"] == "location":
        coords = departure.split(": ")[1]
        departure_text = f'<a href="https://www.google.com/maps?q={coords}">{departure}</a>'
    
    destination_text = destination
    if orders[order_id]["destination_type"] == "location":
        coords = destination.split(": ")[1]
        destination_text = f'<a href="https://www.google.com/maps?q={coords}">{destination}</a>'

    caption_driver = (f"📍 <b>Текущий заказ:</b>\n"
                      f"👤 <b>Клиент:</b> <a href='tg://user?id={client_id}'>{users_db[client_id]['name']}</a>\n"
                      f"📞 <b>Телефон:</b> <code>{users_db[client_id]['phone']}</code>\n"
                      f"🚗 <b>Откуда:</b> {departure_text}\n"
                      f"🎯 <b>Куда:</b> {destination_text}\n"
                      f"⏱ <b>Вы указали:</b> прибытие через {time_minutes} мин")
    
    # Используем edit_main_message вместо прямого редактирования
    await edit_main_message(driver_id, caption_driver, kb_driver, STANDARD_PHOTO)
    
    # Обновляем сообщение клиента
    if client_id in users_db:
        try:
            driver = users_db[driver_id]
            caption_client = (f"✅ Ваш заказ принят! К вам едет:\n\n"
                            f"👤 <a href='tg://user?id={driver_id}'>{driver['name']}</a>\n"
                            f"📞 <code>{driver['phone']}</code>\n"
                            f"🚗 на {driver['car']} • {driver['plate']}\n"
                            f"⏱ <b>Приедет через:</b> {time_minutes} минут\n\n"
                            f"📍 Ожидайте прибытия водителя")
            
            kb_client = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"cancel_order_{order_id}")]
            ])
            
            driver_photo_id = users_db[driver_id].get("photo_id", STANDARD_PHOTO)
            await edit_main_message(client_id, caption_client, kb_client, driver_photo_id)
            
        except Exception as e:
            logger.error(f"Ошибка редактирования сообщения клиенту {client_id}: {e}")

    # Удаляем уведомления у других водителей
    for uid, msg_id in orders[order_id]["driver_msg_id"].items():
        if uid != driver_id:
            try:
                await bot.delete_message(uid, msg_id)
            except Exception as e:
                logger.error(f"Ошибка удаления уведомления у водителя {uid}: {e}")
    
    await state.clear()
    await cb.answer(f"✅ Вы выбрали {time_minutes} минут")

@dp.callback_query(F.data.startswith('open_pre_order_'))
async def open_pre_order(cb: types.CallbackQuery):
    driver_id = cb.from_user.id
    pre_order_id = int(cb.data.split('_')[-1])
    
    if pre_order_id not in pre_orders or pre_orders[pre_order_id]["driver_id"] != driver_id:
        await cb.answer("❌ Ошибка")
        return
    
    pre_order = pre_orders[pre_order_id]
    client_id = pre_order["client_id"]
    
    # Форматируем адреса
    departure_text = pre_order["departure"]
    if pre_order["departure_type"] == "location":
        coords = departure_text.split(": ")[1]
        departure_text = f'<a href="https://www.google.com/maps?q={coords}">{departure_text}</a>'
    
    destination_text = pre_order["destination"]
    if pre_order["destination_type"] == "location":
        coords = destination_text.split(": ")[1]
        destination_text = f'<a href="https://www.google.com/maps?q={coords}">{destination_text}</a>'

    caption_driver = (f"📅 <b>Детали предзаказа:</b>\n\n"
                      f"⏰ <b>Время подачи:</b> {pre_order['datetime']}\n"
                      f"👤 <b>Клиент:</b> <a href='tg://user?id={client_id}'>{users_db[client_id]['name']}</a>\n"
                      f"📞 <b>Телефон:</b> <code>{users_db[client_id]['phone']}</code>\n"
                      f"📍 <b>Откуда:</b> {departure_text}\n"
                      f"🎯 <b>Куда:</b> {destination_text}")
    
    # Используем main_menu вместо прямой кнопки назад
    kb_driver = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚗 На месте", callback_data=f"pre_on_place_{pre_order_id}")],
        [InlineKeyboardButton(text="❌ Отменить предзаказ", callback_data=f"cancel_pre_order_{pre_order_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]  # ← Теперь это вернет в правильное меню
    ])
    
    await edit_main_message(driver_id, caption_driver, kb_driver, STANDARD_PHOTO)
    await cb.answer()
# -----------------------------
# Водитель на месте
# -----------------------------
@dp.callback_query(F.data.startswith('on_place_'))
async def on_place(cb: types.CallbackQuery):
    driver_id = cb.from_user.id
    order_id = int(cb.data.split('_')[-1])
    
    if order_id not in orders or orders[order_id]["driver_id"] != driver_id:
        await cb.answer("❌ Ошибка")
        return
    
    orders[order_id]["status"] = "on_place"
    client_id = orders[order_id]["client_id"]
    
    # Обновляем сообщение клиента с правильным форматом
    if client_id in users_db:
        try:
            driver = users_db[driver_id]
            caption_client = (f"📍 <b>Вас ожидает</b>\n\n"
                            f"👤 <a href='tg://user?id={driver_id}'>{driver['name']}</a>\n"
                            f"🚗 {driver['car']} • {driver['plate']}\n"
                            f"📞 <code>{driver['phone']}</code>")
            
            # Убираем кнопку отмены заказа
            await edit_main_message(client_id, caption_client, None, users_db[driver_id].get("photo_id", STANDARD_PHOTO))
            
        except Exception as e:
            logger.error(f"Ошибка обновления сообщения клиенту {client_id}: {e}")
    
    # Обновляем сообщение водителя - меняем кнопку "На месте" на "Завершить заказ"
    kb_driver = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Завершить заказ", callback_data=f"complete_order_{order_id}")],
        [InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"cancel_order_{order_id}")]
    ])
    
    # Получаем текущий текст сообщения водителя
    driver_text = f"✅ Вы на месте! Ожидайте клиента\n\n{cb.message.caption.split('📍')[1]}"
    await edit_main_message(driver_id, driver_text, kb_driver, STANDARD_PHOTO)
    
    await cb.answer("✅ Статус обновлен - на месте")

@dp.callback_query(F.data.startswith('cancel_pre_order_'))
async def cancel_pre_order(cb: types.CallbackQuery):
    driver_id = cb.from_user.id
    pre_order_id = int(cb.data.split('_')[-1])
    
    if pre_order_id not in pre_orders or pre_orders[pre_order_id]["driver_id"] != driver_id:
        await cb.answer("❌ Ошибка")
        return
    
    pre_order = pre_orders[pre_order_id]
    client_id = pre_order["client_id"]
    
    # Уведомляем клиента
    if client_id in users_db:
        try:
            await bot.send_message(client_id, "❌ Водитель отменил предзаказ")
            # Возвращаем клиента в главное меню
            client = users_db[client_id]
            text = f"👋 Здравствуйте, {client['name']}\n📊 Заказы: {client['stats']}"
            await edit_main_message(client_id, text, main_menu_client(client_id), STANDARD_PHOTO)
        except Exception as e:
            logger.error(f"Ошибка уведомления клиента: {e}")
    
    # Возвращаем водителя в главное меню
    driver = users_db[driver_id]
    status_text = "На линии" if driver.get("status") == "on_line" else "Не на линии"
    text = f"👋 Здравствуйте, {driver['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {driver['stats']}"
    await edit_main_message(driver_id, text, main_menu_driver(driver_id), STANDARD_PHOTO)
    
    # Удаляем предзаказ и перерассылаем другим водителям
    del pre_orders[pre_order_id]
    
    await cb.answer("❌ Предзаказ отменен")
# -----------------------------
# Отмена заказа
# -----------------------------
@dp.callback_query(F.data.startswith('cancel_order_'))
async def cancel_order(cb: types.CallbackQuery):
    user_id = cb.from_user.id
    order_id = int(cb.data.split('_')[-1])
    
    if order_id not in orders:
        await cb.answer("❌ Заказ не найден")
        return
    
    order = orders[order_id]
    
    # Останавливаем анимацию поиска
    if order.get("animation_task"):
        order["animation_task"].cancel()
    
    # Клиент отменяет заказ
    if user_id == order["client_id"]:
        # Уведомляем водителя, если заказ уже принят
        if order["driver_id"]:
            driver_id = order["driver_id"]
            try:
                await bot.send_message(driver_id, "❌ Заказ отменен клиентом")
                # Возвращаем водителя в главное меню
                driver = users_db[driver_id]
                status_text = "На линии" if driver.get("status") == "on_line" else "Не на линии"
                text = f"👋 Здравствуйте, {driver['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {driver['stats']}"
                await edit_main_message(driver_id, text, main_menu_driver(driver_id), STANDARD_PHOTO)
            except Exception as e:
                logger.error(f"Ошибка уведомления водителя: {e}")
        
        # Удаляем уведомления у других водителей
        for uid, msg_id in order["driver_msg_id"].items():
            try:
                await bot.delete_message(uid, msg_id)
            except Exception as e:
                logger.error(f"Ошибка удаления уведомления: {e}")
        
        # Возвращаем клиента в главное меню
        client = users_db[user_id]
        text = f"👋 Здравствуйте, {client['name']}\n📊 Заказы: {client['stats']}"
        await edit_main_message(user_id, text, main_menu_client(user_id), STANDARD_PHOTO)
        
        await cb.answer("❌ Заказ отменен")
    
    # Водитель отменяет заказ
    elif user_id == order["driver_id"]:
        client_id = order["client_id"]
        
        # Уведомляем клиента
        try:
            await bot.send_message(client_id, "❌ Водитель отменил заказ")
            # Возвращаем клиента в главное меню
            client = users_db[client_id]
            text = f"👋 Здравствуйте, {client['name']}\n📊 Заказы: {client['stats']}"
            await edit_main_message(client_id, text, main_menu_client(client_id), STANDARD_PHOTO)
        except Exception as e:
            logger.error(f"Ошибка уведомления клиента: {e}")
        
        # Возвращаем водителя в главное меню
        driver = users_db[user_id]
        status_text = "На линии" if driver.get("status") == "on_line" else "Не на линии"
        text = f"👋 Здравствуйте, {driver['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {driver['stats']}"
        await edit_main_message(user_id, text, main_menu_driver(user_id), STANDARD_PHOTO)
        
        await cb.answer("❌ Заказ отменен")
    
    else:
        await cb.answer("❌ Вы не можете отменить этот заказ")
        return
    
    # Удаляем заказ
    del orders[order_id]

@dp.callback_query(F.data.startswith('pre_on_place_'))
async def pre_on_place(cb: types.CallbackQuery):
    driver_id = cb.from_user.id
    pre_order_id = int(cb.data.split('_')[-1])
    
    if pre_order_id not in pre_orders or pre_orders[pre_order_id]["driver_id"] != driver_id:
        await cb.answer("❌ Ошибка")
        return
    
    pre_orders[pre_order_id]["status"] = "on_place"
    client_id = pre_orders[pre_order_id]["client_id"]
    
    # Обновляем сообщение клиента
    if client_id in users_db:
        try:
            driver = users_db[driver_id]
            caption_client = (f"📍 <b>Вас ожидает</b>\n\n"
                            f"👤 <a href='tg://user?id={driver_id}'>{driver['name']}</a>\n"
                            f"🚗 {driver['car']} • {driver['plate']}\n"
                            f"📞 <code>{driver['phone']}</code>")
            
            await edit_main_message(client_id, caption_client, None, users_db[driver_id].get("photo_id", STANDARD_PHOTO))
            
        except Exception as e:
            logger.error(f"Ошибка обновления сообщения клиенту {client_id}: {e}")
    
    # Обновляем сообщение водителя
    kb_driver = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Завершить предзаказ", callback_data=f"complete_pre_order_{pre_order_id}")],
        [InlineKeyboardButton(text="❌ Отменить предзаказ", callback_data=f"cancel_pre_order_{pre_order_id}")]
    ])
    
    await edit_main_message(driver_id, "✅ Вы на месте! Ожидайте клиента", kb_driver, STANDARD_PHOTO)
    await cb.answer("✅ Статус обновлен - на месте")
# -----------------------------
# Завершение заказа
# -----------------------------
@dp.callback_query(F.data.startswith('complete_order_'))
async def complete_order(cb: types.CallbackQuery):
    driver_id = cb.from_user.id
    order_id = int(cb.data.split('_')[-1])
    
    if order_id not in orders or orders[order_id]["driver_id"] != driver_id:
        await cb.answer("❌ Ошибка")
        return
    
    order = orders[order_id]
    client_id = order["client_id"]
    
    # Увеличиваем статистику
    users_db[driver_id]["stats"] += 1
    if client_id in users_db:
        users_db[client_id]["stats"] += 1
    
    # Уведомляем клиента с кнопкой "Главное меню"
    if client_id in users_db:
        try:
            caption_client = "✅ Поездка завершена! Спасибо за заказ!"
            # Используем кнопку "Главное меню" вместо стандартного меню
            kb_client = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="main_menu")]
            ])
            await edit_main_message(client_id, caption_client, kb_client, STANDARD_PHOTO)
        except Exception as e:
            logger.error(f"Ошибка уведомления клиента: {e}")
    
    # Возвращаем водителя в главное меню
    driver = users_db[driver_id]
    status_text = "На линии" if driver.get("status") == "on_line" else "Не на линии"
    text = f"👋 Здравствуйте, {driver['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {driver['stats']}"
    await edit_main_message(driver_id, text, main_menu_driver(driver_id), STANDARD_PHOTO)
    
    await cb.answer("✅ Заказ завершен")
    
    # Удаляем заказ
    del orders[order_id]

@dp.callback_query(F.data.startswith('complete_pre_order_'))
async def complete_pre_order(cb: types.CallbackQuery):
    driver_id = cb.from_user.id
    pre_order_id = int(cb.data.split('_')[-1])
    
    if pre_order_id not in pre_orders or pre_orders[pre_order_id]["driver_id"] != driver_id:
        await cb.answer("❌ Ошибка")
        return
    
    pre_order = pre_orders[pre_order_id]
    client_id = pre_order["client_id"]
    
    # Увеличиваем статистику
    users_db[driver_id]["stats"] += 1
    if client_id in users_db:
        users_db[client_id]["stats"] += 1
    
    # Уведомляем клиента
    if client_id in users_db:
        try:
            caption_client = "✅ Поездка завершена! Спасибо за предзаказ!"
            kb_client = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="main_menu")]
            ])
            await edit_main_message(client_id, caption_client, kb_client, STANDARD_PHOTO)
        except Exception as e:
            logger.error(f"Ошибка уведомления клиента: {e}")
    
    # Возвращаем водителя в главное меню
    driver = users_db[driver_id]
    status_text = "На линии" if driver.get("status") == "on_line" else "Не на линии"
    text = f"👋 Здравствуйте, {driver['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {driver['stats']}"
    await edit_main_message(driver_id, text, main_menu_driver(driver_id), STANDARD_PHOTO)
    
    await cb.answer("✅ Предзаказ завершен")
    
    # Удаляем предзаказ
    del pre_orders[pre_order_id]

@dp.callback_query(F.data.startswith('complete_pre_order_'))
async def complete_pre_order(cb: types.CallbackQuery):
    driver_id = cb.from_user.id
    pre_order_id = int(cb.data.split('_')[-1])
    
    if pre_order_id not in pre_orders or pre_orders[pre_order_id]["driver_id"] != driver_id:
        await cb.answer("❌ Ошибка")
        return
    
    pre_order = pre_orders[pre_order_id]
    client_id = pre_order["client_id"]
    
    # Увеличиваем статистику
    users_db[driver_id]["stats"] += 1
    if client_id in users_db:
        users_db[client_id]["stats"] += 1
    
    # Уведомляем клиента
    if client_id in users_db:
        try:
            caption_client = "✅ Поездка завершена! Спасибо за предзаказ!"
            kb_client = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="main_menu")]
            ])
            await edit_main_message(client_id, caption_client, kb_client, STANDARD_PHOTO)
        except Exception as e:
            logger.error(f"Ошибка уведомления клиента: {e}")
    
    # Возвращаем водителя в главное меню
    driver = users_db[driver_id]
    status_text = "На линии" if driver.get("status") == "on_line" else "Не на линии"
    text = f"👋 Здравствуйте, {driver['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {driver['stats']}"
    await edit_main_message(driver_id, text, main_menu_driver(driver_id), STANDARD_PHOTO)
    
    await cb.answer("✅ Предзаказ завершен")
    
    # Удаляем предзаказ
    del pre_orders[pre_order_id]

# ★★★★ ДОБАВЛЯЕМ ЗДЕСЬ - ПОСЛЕ complete_pre_order ★★★★
@dp.callback_query(F.data == 'main_menu')
async def main_menu_handler(cb: types.CallbackQuery):
    user_id = cb.from_user.id
    
    if user_id not in users_db:
        await cb.answer("❌ Ошибка")
        return
    
    user = users_db[user_id]
    
    # Проверяем, есть ли у водителя активные предзаказы
    if user["role"] == "driver":
        active_pre_orders = []
        for pre_order_id, pre_order_data in pre_orders.items():
            if pre_order_data["driver_id"] == user_id and pre_order_data["status"] in ["accepted", "on_place"]:
                active_pre_orders.append((pre_order_id, pre_order_data))
        
        # Если есть активные предзаказы, показываем меню с предзаказом
        if active_pre_orders:
            pre_order_id, pre_order = active_pre_orders[0]
            datetime_str = pre_order["datetime"]
            
            status_text = "На линии" if user.get("status") == "on_line" else "Не на линии"
            text = (f"👋 Здравствуйте, {user['name']}\n"
                    f"🔴 Статус: {status_text}\n"
                    f"📊 Выполнено: {user['stats']}\n\n"
                    f"📅 <b>У вас 1 предзаказ на {datetime_str}</b>")

            kb = InlineKeyboardMarkup(inline_keyboard=[])
            if user.get("status") == "on_line":
                kb.inline_keyboard.append([InlineKeyboardButton(text="🔴 Выйти с линии", callback_data="off_line")])
            else:
                kb.inline_keyboard.append([InlineKeyboardButton(text="🟢 Выйти на линию", callback_data="on_line")])
            kb.inline_keyboard.append([InlineKeyboardButton(text="📋 Открыть предзаказ", callback_data=f"open_pre_order_{pre_order_id}")])
            kb.inline_keyboard.append([InlineKeyboardButton(text="⚙️ Настройки", callback_data="settings")])
            kb.inline_keyboard.append([InlineKeyboardButton(text="🛠️ Техподдержка", callback_data="support")])

            await edit_main_message(user_id, text, kb, STANDARD_PHOTO)
            await cb.answer()
            return
    
    # Стандартное главное меню (для клиентов или водителей без активных предзаказов)
    if user["role"] == "client":
        text = f"👋 Здравствуйте, {user['name']}\n📊 Заказы: {user['stats']}"
        await edit_main_message(user_id, text, main_menu_client(user_id), STANDARD_PHOTO)
    else:
        status_text = "На линии" if user.get("status") == "on_line" else "Не на линии"
        text = f"👋 Здравствуйте, {user['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {user['stats']}"
        await edit_main_message(user_id, text, main_menu_driver(user_id), STANDARD_PHOTO)
    
    await cb.answer()

# -----------------------------
# Запуск бота
# -----------------------------
async def main():
    logger.info("🚀 Бот запускается...")
    logger.info(f"📊 Загружено пользователей: {len(users_db)}")
    logger.info(f"📊 Активных заказов: {len(orders)}")

# -----------------------------
# Переключение статуса водителя + проверка активных заказов
# -----------------------------
@dp.callback_query(F.data.in_(['on_line', 'off_line']))
async def toggle_line_status(cb: types.CallbackQuery):
    driver_id = cb.from_user.id
    
    # Проверяем, что пользователь зарегистрирован как водитель
    if driver_id not in users_db or users_db[driver_id].get("role") != "driver":
        await cb.answer("❌ Доступно только для водителей")
        return
        
    user = users_db[driver_id]
    user["status"] = "on_line" if cb.data == "on_line" else "off_line"
    status_text = "На линии" if user["status"] == "on_line" else "Не на линии"
    text = f"👋 Здравствуйте, {user['name']}\n🔴 Статус: {status_text}\n📊 Выполнено: {user['stats']}"
    await edit_main_message(driver_id, text, main_menu_driver(driver_id), STANDARD_PHOTO)
    
    # Если водитель вышел на линию - проверяем активные заказы
    if cb.data == "on_line":
        await check_active_orders_for_driver(driver_id)
    
    await cb.answer("✅ Статус обновлен")
# -----------------------------
# Функция проверки активных заказов для водителя
# -----------------------------
async def check_active_orders_for_driver(driver_id):
    """Проверяет и отправляет активные заказы водителю, который только что вышел на линию"""
    active_orders = [order_id for order_id, order_data in orders.items() 
                    if order_data["status"] == "searching" and order_data["driver_id"] is None]
    
    if not active_orders:
        return  # Нет активных заказов
    
    logger.info(f"Найдено {len(active_orders)} активных заказов для водителя {driver_id}")
    
    for order_id in active_orders:
        order = orders[order_id]
        client_id = order["client_id"]
        
        # Проверяем, не отправляли ли уже этому водителю этот заказ
        if driver_id in order["driver_msg_id"]:
            continue
            
        try:
            client = users_db[client_id]
            departure_text = order["departure"]
            if order["departure_type"] == "location":
                coords = departure_text.split(": ")[1]
                departure_text = f'<a href="https://www.google.com/maps?q={coords}">{departure_text}</a>'
            
            destination_text = order["destination"]
            if order["destination_type"] == "location":
                coords = destination_text.split(": ")[1]
                destination_text = f'<a href="https://www.google.com/maps?q={coords}">{destination_text}</a>'
            
            order_text = (f"🚕 <b>АКТИВНЫЙ ЗАКАЗ</b> (ожидает водителя)\n\n"
                         f"👤 <b>Клиент:</b> <a href='tg://user?id={client_id}'>{client['name']}</a>\n"
                         f"📞 <b>Телефон:</b> <code>{client['phone']}</code>\n"
                         f"📍 <b>Откуда:</b> {departure_text}\n"
                         f"🎯 <b>Куда:</b> {destination_text}")
            
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Принять заказ", callback_data=f"accept_order_{order_id}")]
            ])
            
            msg = await bot.send_message(driver_id, order_text, reply_markup=kb)
            orders[order_id]["driver_msg_id"][driver_id] = msg.message_id
            
            logger.info(f"Отправлен активный заказ {order_id} водителю {driver_id}")
            
        except Exception as e:
            logger.error(f"Ошибка отправки активного заказа {order_id} водителю {driver_id}: {e}")
# -----------------------------
# Техподдержка (заглушка)
# -----------------------------
@dp.callback_query(F.data == 'support')
async def support(cb: types.CallbackQuery):
    await cb.answer("📞 Техподдержка пока недоступна", show_alert=True)

# -----------------------------
# Запуск бота
# -----------------------------
async def main():
    logger.info("🚀 Бот запускается...")
    logger.info(f"📊 Загружено пользователей: {len(users_db)}")
    logger.info(f"📊 Активных заказов: {len(orders)}")
    
    try:
        # Удаляем вебхук (если был установлен ранее)
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("✅ Вебхук удален")
        
        # Запускаем polling
        logger.info("✅ Бот успешно запущен и ожидает сообщений...")
        await dp.start_polling(bot, skip_updates=True)
        
    except Exception as e:
        logger.error(f"❌ Ошибка при запуске бота: {e}")
    finally:
        await bot.session.close()

if __name__ == "__main__":
    # Запускаем бота с обработкой KeyboardInterrupt (Ctrl+C)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("⏹️ Бот остановлен пользователем")