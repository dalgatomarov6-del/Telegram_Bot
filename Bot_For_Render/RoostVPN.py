import asyncio
import sqlite3
import logging
import secrets
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import LabeledPrice, PreCheckoutQuery
from apscheduler.schedulers.asyncio import AsyncIOScheduler

# ========== КОНФИГУРАЦИЯ ==========
ADMIN_IDS = [5503338424, 8553278275]
TOKEN = "8722506365:AAEBCF-S8ujvXGwe6inzmZDmsp5sRSPYy1Y"
SUPPORT_LINK = "https://t.me/Roost_DP"
CHANNEL_LINK = "https://t.me/RoostVPN"
CHANNEL_USERNAME = "@RoostVPN"

BASE_VLESS_LINK = "vless://14f33ee3-33c5-42d9-843d-72d30ef049c1@109.120.133.149:443?encryption=none&security=reality&flow=xtls-rprx-vision&sni=www.googletagmanager.com&fp=chrome&pbk=i0gdkrLmhmgg3e4JIOCv8aR8Y3xh1WRwKrU_03NVzzE&sid=b5d8d8c9e6ccb76d&country=Sweden"
AMNEZIA_VPN_LINK = "vpn://AAACwHjatZLNSsQwEMfvfYqS8xo2bV3sHvUggh948CSyxCZqwSZ1kriuS08i-BS-g-hBXPAZ0jeyzbYrLX7gwTlNZn7zz_xD5p5fBUqk0DQVHBQa-8euVsd8lXWpCkI0E_w2pWvTFPi5ocDQoEt_NsY9IdfOJehaJ1oPR8PerAOUORVcTyhjwFW9FyJDvIEJ_pLWQIWqNSc5SC1r3LAcdcBidSoGf_J4A3TWt-dqPzuLwn_xpZPvfbnsZKmDGD-j5lJv_WKp4lQCaa5TKWrEPtqn8t6-2xffPttFeVc-2Fe7qApv7cSFVHqfZny5fYxJMMQkDDGJ4hYRVfvgmgOkjHGxOTtSbgENhjdETpWaSvc_0E68TXavDkfZXsBbheYdg6A5m0qhvRSk1MgrvA93B7cE"

PROMO_CODES = {"FAWR33901GH": 100, "GARV45214GH": 200, "KZHD54915JX": 300, "GHTY59139TA": 400, "ARFL19543YU": 500}

logging.basicConfig(level=logging.INFO)
bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN))
dp = Dispatcher()

# ========== БАЗА ДАННЫХ ==========
def init_db():
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users 
                 (user_id INTEGER PRIMARY KEY, 
                  balance REAL, 
                  total_tariff_price REAL DEFAULT 0,
                  bonus_2000 INTEGER DEFAULT 0,
                  premium_until INTEGER DEFAULT 0,
                  first_seen INTEGER DEFAULT 0)''')  # Добавили поле first_seen
    c.execute('''CREATE TABLE IF NOT EXISTS configs 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  name TEXT,
                  price REAL,
                  active INTEGER DEFAULT 1,
                  created_at INTEGER)''')
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('SELECT balance, total_tariff_price, premium_until FROM users WHERE user_id = ?', (user_id,))
    row = c.fetchone()
    conn.close()
    if row:
        return {'balance': row[0], 'total_tariff_price': row[1], 'premium_until': row[2]}
    return {'balance': 0.0, 'total_tariff_price': 0.0, 'premium_until': 0}

def get_user_configs(user_id, only_active=True):
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    if only_active:
        c.execute('SELECT id, name, price FROM configs WHERE user_id = ? AND active = 1', (user_id,))
    else:
        c.execute('SELECT id, name, price, active FROM configs WHERE user_id = ?', (user_id,))
    rows = c.fetchall()
    conn.close()
    return [{'id': r[0], 'name': r[1], 'price': r[2]} for r in rows]

def add_config(user_id, name, price):
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('INSERT INTO configs (user_id, name, price, active, created_at) VALUES (?, ?, ?, 1, ?)',
              (user_id, name, price, int(datetime.now().timestamp())))
    if price in (5, 11, 15):
        c.execute('UPDATE users SET total_tariff_price = total_tariff_price + ? WHERE user_id = ?', (price, user_id))
    conn.commit()
    conn.close()

def rename_config(user_id, config_id, new_name):
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('UPDATE configs SET name = ? WHERE id = ? AND user_id = ?', (new_name, config_id, user_id))
    conn.commit()
    conn.close()

def remove_config(user_id, config_id):
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('SELECT price FROM configs WHERE id = ? AND user_id = ? AND active = 1', (config_id, user_id))
    row = c.fetchone()
    if row:
        price = row[0]
        c.execute('UPDATE configs SET active = 0 WHERE id = ?', (config_id,))
        if price in (5, 11, 15):
            c.execute('UPDATE users SET total_tariff_price = total_tariff_price - ? WHERE user_id = ?', (price, user_id))
    conn.commit()
    conn.close()

def update_balance(user_id, amount, is_deposit=False):
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('SELECT balance, bonus_2000 FROM users WHERE user_id = ?', (user_id,))
    res = c.fetchone()
    bonus_msg = ''
    if res:
        bal, claimed = res
        if is_deposit and amount == 2000 and claimed == 0:
            amount += 500
            bonus_msg = "\n🎁 Бонус +500 ₽!"
            c.execute('UPDATE users SET bonus_2000 = 1 WHERE user_id = ?', (user_id,))
        c.execute('UPDATE users SET balance = ? WHERE user_id = ?', (bal + amount, user_id))
    else:
        # При первом пополнении/действии запоминаем время first_seen
        now = int(datetime.now().timestamp())
        c.execute('INSERT INTO users (user_id, balance, total_tariff_price, bonus_2000, first_seen) VALUES (?, ?, ?, ?, ?)',
                  (user_id, 30.0 + amount, 0.0, 1 if amount==2000 else 0, now))
    conn.commit()
    conn.close()
    return bonus_msg

def set_premium(user_id, days=1):
    until = int(datetime.now().timestamp()) + days * 86400
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('UPDATE users SET premium_until = ? WHERE user_id = ?', (until, user_id))
    # Удаляем старую королевскую конфигурацию, если есть
    c.execute('DELETE FROM configs WHERE user_id = ? AND name LIKE "%Королевский%"', (user_id,))
    c.execute('INSERT INTO configs (user_id, name, price, active, created_at) VALUES (?, ?, ?, 1, ?)',
              (user_id, "👑 Королевский (20 ₽/24ч)", 20, int(datetime.now().timestamp())))
    conn.commit()
    conn.close()

def is_premium(user_id):
    data = get_user(user_id)
    return data['premium_until'] > int(datetime.now().timestamp())

def delete_user_data(user_id):
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('DELETE FROM users WHERE user_id = ?', (user_id,))
    c.execute('DELETE FROM configs WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()

def get_all_users():
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('SELECT user_id, first_seen FROM users')
    users = [(row[0], row[1]) for row in c.fetchall()]
    conn.close()
    return users

# ========== ВСПОМОГАТЕЛЬНЫЕ ==========
def get_main_text(user_id):
    data = get_user(user_id)
    bal = data['balance']
    total_tariff = data['total_tariff_price']
    premium = is_premium(user_id)
    if premium:
        remaining = data['premium_until'] - int(datetime.now().timestamp())
        hours = remaining // 3600
        tariff_line = f"👑 Королевский (активен {hours} ч) + обычные: {total_tariff:.2f} ₽/день"
    else:
        tariff_line = f"💰 Ежедневный платёж: {total_tariff:.2f} ₽"
        if total_tariff == 0:
            tariff_line += "\n(нет активных тарифов)"
    text = f"```\n👤 Главное меню\n├ 🆔 {user_id}\n├ 💳 {tariff_line}\n├ 💸 Баланс: {bal:.2f} ₽\n└ 📅 Статус: Активен ✅\n```\nВыберите действие:"
    return text

async def check_sub(user_id, message_or_call):
    if user_id in ADMIN_IDS:
        return True
    try:
        member = await bot.get_chat_member(CHANNEL_USERNAME, user_id)
        if member.status in ('left', 'kicked'):
            raise Exception
        return True
    except:
        kb = InlineKeyboardBuilder()
        kb.row(types.InlineKeyboardButton(text="📢 Подписаться", url=CHANNEL_LINK))
        kb.row(types.InlineKeyboardButton(text="🔄 Проверить", callback_data="check_sub"))
        text = "🚨 Подпишитесь на канал, чтобы пользоваться ботом."
        if isinstance(message_or_call, types.Message):
            await message_or_call.answer(text, reply_markup=kb.as_markup())
        else:
            await message_or_call.message.answer(text, reply_markup=kb.as_markup())
        return False

def generate_happ_link(user_id, username):
    status = "✅ Активен" if is_premium(user_id) else "❌ Неактивен"
    desc = f"@{username} | {status} | 10GB/день"
    import urllib.parse
    group = urllib.parse.quote("RoostVPN🕊️")
    name = urllib.parse.quote("🇸🇪 Швеция")
    link = f"{BASE_VLESS_LINK}&group={group}&remark={name}&description={urllib.parse.quote(desc)}#RoostVPN"
    return link

# ========== КЛАВИАТУРА ==========
def main_kb():
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🚀 Активировать VPN", callback_data="activate_vpn_main"), width=1)
    builder.row(types.InlineKeyboardButton(text="💸 Пополнить баланс", callback_data="recharge_menu"), width=1)
    builder.row(
        types.InlineKeyboardButton(text="🎁 Промокод", callback_data="enter_promo"),
        types.InlineKeyboardButton(text="👥 Рефералы", callback_data="referral")
    )
    builder.row(
        types.InlineKeyboardButton(text="📢 Канал", url=CHANNEL_LINK),
        types.InlineKeyboardButton(text="🛠 Техподдержка", url=SUPPORT_LINK)
    )
    builder.row(types.InlineKeyboardButton(text="ℹ️ Информация", callback_data="info_menu"), width=1)
    return builder.as_markup()

# ========== FSM СОСТОЯНИЯ ==========
class PromoState(StatesGroup):
    waiting = State()
class DepositState(StatesGroup):
    waiting_amount = State()
class TariffAppState(StatesGroup):
    waiting_app = State()
class RenameConfigState(StatesGroup):
    waiting_new_name = State()

# ========== ОБРАБОТЧИКИ ==========
@dp.message(Command("start"))
async def start_cmd(message: types.Message):
    args = message.text.split()
    ref_id = int(args[1]) if len(args) > 1 and args[1].isdigit() else None
    if not await check_sub(message.from_user.id, message):
        return
    uid = message.from_user.id
    
    # Записываем время первого запуска, если пользователь новый
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('SELECT first_seen FROM users WHERE user_id = ?', (uid,))
    row = c.fetchone()
    if not row:
        now = int(datetime.now().timestamp())
        c.execute('INSERT INTO users (user_id, balance, total_tariff_price, bonus_2000, first_seen) VALUES (?, ?, ?, ?, ?)',
                  (uid, 30.0, 0.0, 0, now))
    conn.commit()
    conn.close()
    
    if ref_id and ref_id != uid:
        update_balance(ref_id, 5.0)
    await message.answer(get_main_text(uid), reply_markup=main_kb())

@dp.callback_query(F.data == "check_sub")
async def check_sub_cb(call: types.CallbackQuery):
    if await check_sub(call.from_user.id, call):
        await call.message.delete()
        await call.message.answer(get_main_text(call.from_user.id), reply_markup=main_kb())
    else:
        await call.answer("❌ Вы не подписаны", show_alert=True)

@dp.callback_query(F.data == "to_main")
async def to_main(call: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text(get_main_text(call.from_user.id), reply_markup=main_kb())

# ========== НОВЫЙ ЭКРАН АКТИВАЦИИ ==========
@dp.callback_query(F.data == "activate_vpn_main")
async def activate_vpn_main(call: types.CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="➕ Создать конфигурацию", callback_data="create_config"), width=1)
    builder.row(types.InlineKeyboardButton(text="⚙️ Настроить имеющуюся", callback_data="manage_configs"), width=1)
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="to_main"))
    await call.message.edit_text("📱 **Управление VPN**\nВыберите действие:", reply_markup=builder.as_markup())

# ---------- СОЗДАНИЕ КОНФИГУРАЦИИ (покупка тарифа) ----------
@dp.callback_query(F.data == "create_config")
async def create_config(call: types.CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="📺 YouTube — 5 ₽/день", callback_data="buy_5"))
    builder.row(types.InlineKeyboardButton(text="🌐 Базовый — 11 ₽/день", callback_data="buy_11"))
    builder.row(types.InlineKeyboardButton(text="⚡ Скоростной — 15 ₽/день", callback_data="buy_15"))
    builder.row(types.InlineKeyboardButton(text="👑 Королевский — 20 ₽/24ч (10 ГБ)", callback_data="buy_20"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="activate_vpn_main"))
    await call.message.edit_text("🎫 **Выберите тариф для покупки:**", reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("buy_"))
async def buy_tariff(call: types.CallbackQuery, state: FSMContext):
    price = float(call.data.split("_")[1])
    uid = call.from_user.id
    bal = get_user(uid)['balance']
    if bal < price:
        await call.answer(f"❌ Не хватает {price - bal:.2f} ₽", show_alert=True)
        return

    if price == 20:
        await state.update_data(price=price)
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="🌀 Happ", callback_data="pay_app_happ"))
        builder.row(types.InlineKeyboardButton(text="💎 AmneziaVPN", callback_data="pay_app_amnezia"))
        builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="create_config"))
        await call.message.edit_text("📱 **Каким приложением пользуетесь?**", reply_markup=builder.as_markup())
        await state.set_state(TariffAppState.waiting_app)
        return

    # Обычные тарифы (5,11,15)
    update_balance(uid, -price)
    add_config(uid, f"📺 {int(price)} ₽/день", price)
    await call.answer("✅ Тариф активирован!", show_alert=True)
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="create_config"))
    await call.message.edit_text("✅ Тариф успешно добавлен! Он будет списываться ежедневно.\nВы можете добавить ещё или вернуться.", reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("pay_app_"), TariffAppState.waiting_app)
async def process_paid_app(call: types.CallbackQuery, state: FSMContext):
    app = call.data.split("_")[2]
    data = await state.get_data()
    price = data.get('price', 20)
    uid = call.from_user.id
    if get_user(uid)['balance'] < price:
        await call.answer("❌ Недостаточно средств", show_alert=True)
        await state.clear()
        return
    update_balance(uid, -price)
    set_premium(uid, days=1)
    user = await bot.get_chat(uid)
    username = user.username or str(uid)
    if app == "happ":
        link = generate_happ_link(uid, username)
        app_name = "Happ"
    else:
        link = AMNEZIA_VPN_LINK
        app_name = "AmneziaVPN"
    await call.message.delete()
    await call.message.answer(f"✅ **Королевский тариф активирован!**\nСписано {price} ₽\n\n🔗 Ваша конфигурация для {app_name} (нажмите для копирования):")
    await call.message.answer(f"```\n{link}\n```", parse_mode="MARKDOWN")
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🏠 Главное меню", callback_data="to_main"))
    await call.message.answer("Возврат в меню:", reply_markup=builder.as_markup())
    await state.clear()

# ---------- УПРАВЛЕНИЕ КОНФИГУРАЦИЯМИ ----------
@dp.callback_query(F.data == "manage_configs")
async def manage_configs(call: types.CallbackQuery):
    uid = call.from_user.id
    configs = get_user_configs(uid, only_active=True)
    if not configs:
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="activate_vpn_main"))
        await call.message.edit_text("❌ У вас нет активных конфигураций.\nСначала создайте тариф через «Создать конфигурацию».", reply_markup=builder.as_markup())
        return
    builder = InlineKeyboardBuilder()
    for cfg in configs:
        builder.row(types.InlineKeyboardButton(text=f"📁 {cfg['name']} ({cfg['price']} ₽/день)", callback_data=f"noop"), width=1)
        builder.row(
            types.InlineKeyboardButton(text="❌ Удалить", callback_data=f"del_conf_{cfg['id']}"),
            types.InlineKeyboardButton(text="✏️ Переименовать", callback_data=f"rename_conf_{cfg['id']}")
        )
        builder.row(types.InlineKeyboardButton(text="───────────", callback_data="noop"), width=1)
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="activate_vpn_main"))
    await call.message.edit_text("⚙️ **Ваши конфигурации**\nВыберите действие:", reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("del_conf_"))
async def delete_config(call: types.CallbackQuery):
    cfg_id = int(call.data.split("_")[2])
    uid = call.from_user.id
    remove_config(uid, cfg_id)
    await call.answer("✅ Конфигурация удалена. Деньги перестанут списываться.", show_alert=True)
    await manage_configs(call)

@dp.callback_query(F.data.startswith("rename_conf_"))
async def rename_config_start(call: types.CallbackQuery, state: FSMContext):
    cfg_id = int(call.data.split("_")[2])
    await state.update_data(rename_config_id=cfg_id)
    await call.message.edit_text("✏️ Введите новое название для конфигурации (максимум 30 символов):")
    await state.set_state(RenameConfigState.waiting_new_name)

@dp.message(RenameConfigState.waiting_new_name)
async def rename_config_finish(msg: types.Message, state: FSMContext):
    new_name = msg.text.strip()[:30]
    if not new_name:
        await msg.answer("❌ Название не может быть пустым.")
        return
    data = await state.get_data()
    cfg_id = data.get('rename_config_id')
    if cfg_id:
        rename_config(msg.from_user.id, cfg_id, new_name)
        await msg.answer(f"✅ Конфигурация переименована в «{new_name}».")
    else:
        await msg.answer("❌ Ошибка: конфигурация не найдена.")
    await state.clear()
    await msg.answer(get_main_text(msg.from_user.id), reply_markup=main_kb())

@dp.callback_query(F.data == "noop")
async def noop(call: types.CallbackQuery):
    await call.answer()

# ========== ПОПОЛНЕНИЕ ==========
@dp.callback_query(F.data == "recharge_menu")
async def recharge_menu(call: types.CallbackQuery, state: FSMContext):
    builder = InlineKeyboardBuilder()
    amounts = [100, 250, 500, 1000, 2000]
    for am in amounts:
        stars = am // 2
        builder.row(types.InlineKeyboardButton(text=f"⭐ {stars} звёзд  →  💸 {am} ₽", callback_data=f"deposit_{am}"))
    builder.row(types.InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_deposit"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="to_main"))
    await call.message.edit_text(
        "💎 **Пополнение через Telegram Stars**\n⭐ 1 звезда = 2 ₽\nВыберите сумму или отправьте число от 50 до 10000:",
        reply_markup=builder.as_markup()
    )
    await state.set_state(DepositState.waiting_amount)

@dp.callback_query(F.data == "cancel_deposit")
async def cancel_deposit(call: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("❌ Операция пополнения отменена.", reply_markup=InlineKeyboardBuilder().row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="to_main")).as_markup())

@dp.callback_query(F.data.startswith("deposit_"))
async def deposit_fixed(call: types.CallbackQuery, state: FSMContext):
    rub = int(call.data.split("_")[1])
    stars = rub // 2
    order = secrets.token_hex(8)
    await state.update_data(order=order, rubles=rub, stars=stars)
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title="RoostVPN",
        description=f"Пополнение на {rub} ₽",
        payload=f"deposit_{order}_{rub}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{rub} ₽", amount=stars)],
        start_parameter="roost_deposit"
    )
    await call.answer()

@dp.message(DepositState.waiting_amount)
async def deposit_custom(msg: types.Message, state: FSMContext):
    if not msg.text.isdigit():
        await msg.answer("❌ Введите число (сумму в рублях)")
        return
    rub = int(msg.text)
    if rub < 50 or rub > 10000:
        await msg.answer("❌ Сумма от 50 до 10000 ₽")
        return
    stars = rub // 2
    order = secrets.token_hex(8)
    await state.update_data(order=order, rubles=rub, stars=stars)
    await bot.send_invoice(
        chat_id=msg.chat.id,
        title="RoostVPN",
        description=f"Пополнение на {rub} ₽",
        payload=f"deposit_{order}_{rub}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{rub} ₽", amount=stars)],
        start_parameter="roost_deposit"
    )
    await state.clear()

@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)

@dp.message(F.successful_payment)
async def success_pay(msg: types.Message):
    payload = msg.successful_payment.invoice_payload
    parts = payload.split("_")
    rub = int(parts[2])
    bonus = update_balance(msg.from_user.id, rub, is_deposit=(rub==2000))
    await msg.answer(f"✅ Оплачено {rub} ₽{bonus}\nБаланс: {get_user(msg.from_user.id)['balance']:.2f} ₽")
    await msg.answer(get_main_text(msg.from_user.id), reply_markup=main_kb())

# ========== ПРОМОКОДЫ ==========
@dp.callback_query(F.data == "enter_promo")
async def promo_start(call: types.CallbackQuery, state: FSMContext):
    await call.message.edit_text("✍️ Введите промокод:")
    await state.set_state(PromoState.waiting)

@dp.message(PromoState.waiting)
async def promo_apply(msg: types.Message, state: FSMContext):
    code = msg.text.upper()
    if code in PROMO_CODES:
        update_balance(msg.from_user.id, PROMO_CODES[code])
        await msg.answer(f"✅ Активирован {PROMO_CODES[code]} ₽")
    else:
        await msg.answer("❌ Неверный код")
    await state.clear()
    await msg.answer(get_main_text(msg.from_user.id), reply_markup=main_kb())

# ========== РЕФЕРАЛЫ ==========
@dp.callback_query(F.data == "referral")
async def referral(call: types.CallbackQuery):
    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start={call.from_user.id}"
    await call.message.edit_text(f"👥 **Реферальная система**\nЗа каждого друга: +5 ₽\nВаша ссылка:\n`{link}`", reply_markup=InlineKeyboardBuilder().row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="to_main")).as_markup())

# ========== ИНФОРМАЦИОННЫЕ РАЗДЕЛЫ ==========
@dp.callback_query(F.data == "info_menu")
async def info_menu(call: types.CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="👥 Пользователи", callback_data="info_users"))  # НОВАЯ КНОПКА
    builder.row(types.InlineKeyboardButton(text="📜 Политика конфиденциальности", callback_data="info_privacy"))
    builder.row(types.InlineKeyboardButton(text="⚖️ Пользовательское соглашение", callback_data="info_terms"))
    builder.row(types.InlineKeyboardButton(text="📏 Правила сервиса", callback_data="info_rules"))
    builder.row(types.InlineKeyboardButton(text="📖 О сервисе", callback_data="info_about"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="to_main"))
    await call.message.edit_text("ℹ️ **Информация**", reply_markup=builder.as_markup())

# ========== НОВАЯ ФУНКЦИЯ — ПОКАЗ ПОЛЬЗОВАТЕЛЕЙ ==========
@dp.callback_query(F.data == "info_users")
async def info_users(call: types.CallbackQuery):
    # Проверяем, что пользователь — админ
    if call.from_user.id not in ADMIN_IDS:
        await call.answer("❌ Только для администраторов!", show_alert=True)
        return
    
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    
    # Получаем всех пользователей с датой первого входа
    c.execute('SELECT user_id, first_seen FROM users ORDER BY first_seen DESC')
    rows = c.fetchall()
    conn.close()
    
    if not rows:
        await call.message.edit_text("📭 **Список пользователей пуст**\n\nПока никто не запустил бота.", reply_markup=InlineKeyboardBuilder().row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="info_menu")).as_markup())
        return
    
    # Формируем сообщение
    text = "👥 **Список пользователей бота:**\n\n"
    for user_id, first_seen in rows:
        if first_seen and first_seen > 0:
            date = datetime.fromtimestamp(first_seen).strftime("%d.%m.%Y %H:%M")
        else:
            date = "дата неизвестна"
        text += f"└ 🆔 `{user_id}` — {date}\n"
    
    text += f"\n📊 **Всего пользователей:** {len(rows)}"
    
    # Добавляем кнопку назад
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="info_menu"))
    
    await call.message.edit_text(text, reply_markup=builder.as_markup())

@dp.callback_query(F.data == "info_privacy")
async def info_privacy(call: types.CallbackQuery):
    text = "📜 **Политика конфиденциальности**\n\nМы собираем только ваш ID и дату регистрации. Данные не передаются третьим лицам."
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="info_menu"))
    await call.message.edit_text(text, reply_markup=builder.as_markup())

@dp.callback_query(F.data == "info_terms")
async def info_terms(call: types.CallbackQuery):
    text = "⚖️ **Пользовательское соглашение**\n\nИспользуя бота, вы соглашаетесь с условиями.\nАдминистрация не несёт ответственности за убытки."
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="info_menu"))
    await call.message.edit_text(text, reply_markup=builder.as_markup())

@dp.callback_query(F.data == "info_rules")
async def info_rules(call: types.CallbackQuery):
    text = "📏 **Правила сервиса**\n\n1. Запрещено использовать VPN для незаконных действий\n2. Не передавайте свои ключи третьим лицам\n3. За нарушения — блокировка без возврата"
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="info_menu"))
    await call.message.edit_text(text, reply_markup=builder.as_markup())

@dp.callback_query(F.data == "info_about")
async def info_about(call: types.CallbackQuery):
    text = "📖 **О сервисе RoostVPN**\n\nМы предоставляем быстрый и безопасный VPN-доступ. Поддержка 24/7."
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="info_menu"))
    await call.message.edit_text(text, reply_markup=builder.as_markup())

# ========== АДМИН КОМАНДЫ ==========
@dp.message(Command("pay"))
async def admin_pay(msg: types.Message):
    if msg.from_user.id not in ADMIN_IDS:
        return
    args = msg.text.split()
    if len(args) != 3:
        await msg.answer("❌ /pay user_id сумма")
        return
    try:
        uid = int(args[1])
        amount = float(args[2])
        update_balance(uid, amount, is_deposit=True)
        await msg.answer(f"✅ Начислено {amount} ₽ пользователю {uid}")
        await bot.send_message(uid, f"🎁 **Подарок!** +{amount} ₽")
    except:
        await msg.answer("❌ Ошибка")

@dp.message(Command("del"))
async def admin_del(msg: types.Message):
    if msg.from_user.id not in ADMIN_IDS:
        return
    args = msg.text.split()
    if len(args) != 2 or not args[1].isdigit():
        await msg.answer("❌ /del user_id")
        return
    uid = int(args[1])
    delete_user_data(uid)
    await msg.answer(f"✅ Пользователь {uid} удалён")

@dp.message(Command("news"))
async def admin_news(msg: types.Message):
    if msg.from_user.id not in ADMIN_IDS:
        return
    news_text = msg.text.replace("/news", "").strip()
    if not news_text:
        await msg.answer("❌ Укажите текст")
        return
    users = get_all_users()
    sent = 0
    for uid, _ in users:
        try:
            await bot.send_message(uid, f"📢 **Новости**\n\n{news_text}")
            sent += 1
            await asyncio.sleep(0.05)
        except:
            pass
    await msg.answer(f"✅ Отправлено {sent} пользователям")

# ========== ЕЖЕДНЕВНОЕ СПИСАНИЕ ==========
async def daily_billing():
    conn = sqlite3.connect('roost_vpn.db')
    c = conn.cursor()
    c.execute('SELECT user_id, balance, total_tariff_price FROM users WHERE total_tariff_price > 0')
    for uid, bal, total in c.fetchall():
        if bal >= total:
            c.execute('UPDATE users SET balance = balance - ? WHERE user_id = ?', (total, uid))
        else:
            c.execute('UPDATE configs SET active = 0 WHERE user_id = ? AND price IN (5,11,15)', (uid,))
            c.execute('UPDATE users SET total_tariff_price = 0 WHERE user_id = ?', (uid,))
    now = int(datetime.now().timestamp())
    c.execute('UPDATE users SET premium_until = 0 WHERE premium_until <= ? AND premium_until > 0', (now,))
    c.execute('UPDATE configs SET active = 0 WHERE user_id IN (SELECT user_id FROM users WHERE premium_until = 0) AND name LIKE "%Королевский%"')
    conn.commit()
    conn.close()

# ========== ЗАПУСК ==========
async def main():
    init_db()
    scheduler = AsyncIOScheduler()
    scheduler.add_job(daily_billing, "interval", hours=24)
    scheduler.start()
    print("✅ Бот RoostVPN запущен. Все требования выполнены.")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())