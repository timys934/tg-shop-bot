import os, json, asyncio, base64, html as html_lib
from datetime import datetime, timezone
import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import (Message, CallbackQuery, PreCheckoutQuery,
    LabeledPrice, InlineKeyboardMarkup, InlineKeyboardButton)

BOT_TOKEN = os.environ["BOT_TOKEN"]
GH_TOKEN  = os.environ.get("GITHUB_TOKEN", "")
GH_REPO   = os.environ.get("GITHUB_REPOSITORY", "")

REF_LINK   = "https://t.me/tony_starsbot?start=ref9138578612"
CONTACT    = "@O101010101O1"
STATE_FILE = "state.json"

DEFAULT_CATEGORIES = {
    "roblox": {
        "name": "🎮 Roblox",
        "subcategories": {
            "steal_an_egg": {
                "name": "🥚 Steal an Egg",
                "products": {
                    "p1": {"name": "Товар 1", "description": "Описание товара 1", "price": 1},
                    "p2": {"name": "Товар 2", "description": "Описание товара 2", "price": 5},
                }
            },
            "other": {
                "name": "🎯 Другое",
                "products": {
                    "p3": {"name": "Товар 3", "description": "Описание товара 3", "price": 10},
                }
            }
        }
    },
    "minecraft": {
        "name": "⛏ Minecraft",
        "subcategories": {
            "items": {
                "name": "📦 Предметы",
                "products": {
                    "m1": {"name": "Алмазы x64", "description": "64 алмаза", "price": 5},
                }
            }
        }
    }
}

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
_lock = asyncio.Lock()

def esc(s): return html_lib.escape(str(s), quote=False)
def _h(): return {"Authorization": f"token {GH_TOKEN}", "Accept": "application/vnd.github+json"}
def _empty(): return {"admin_id": None, "purchases": [], "notified": [], "categories": dict(DEFAULT_CATEGORIES)}
def _norm(s):
    if not isinstance(s, dict): return _empty()
    s.setdefault("admin_id", None)
    s.setdefault("purchases", [])
    s.setdefault("notified", [])
    s.setdefault("categories", dict(DEFAULT_CATEGORIES))
    return s

async def _read_state():
    if not GH_TOKEN or not GH_REPO:
        if os.path.exists(STATE_FILE):
            return _norm(json.loads(open(STATE_FILE, encoding="utf-8").read())), None
        return _empty(), None
    url = f"https://api.github.com/repos/{GH_REPO}/contents/{STATE_FILE}"
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(url, headers=_h())
        if r.status_code == 200:
            data = r.json()
            txt = base64.b64decode(data["content"]).decode()
            return _norm(json.loads(txt) if txt.strip() else _empty()), data["sha"]
    except Exception as e: print(f"read_state: {e}")
    return _empty(), None

async def _write_state(state, sha):
    if not GH_TOKEN or not GH_REPO:
        open(STATE_FILE, "w", encoding="utf-8").write(json.dumps(state, ensure_ascii=False, indent=2))
        return True
    url = f"https://api.github.com/repos/{GH_REPO}/contents/{STATE_FILE}"
    content = base64.b64encode(json.dumps(state, ensure_ascii=False, indent=2).encode()).decode()
    payload = {"message": "Update state [skip ci]", "content": content}
    if sha: payload["sha"] = sha
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.put(url, headers=_h(), json=payload)
        return r.status_code in (200, 201)
    except Exception as e: print(f"write_state: {e}"); return False

async def update_state(mutator):
    async with _lock:
        for i in range(3):
            state, sha = await _read_state()
            result = mutator(state)
            if await _write_state(state, sha):
                return result if result is not None else True
            await asyncio.sleep(0.5 + i)
        return None

def find_product(state, product_id):
    """Ищет товар по id во всех категориях/подкатегориях."""
    cats = state.get("categories") or {}
    for cat_id, cat in cats.items():
        for sub_id, sub in (cat.get("subcategories") or {}).items():
            prods = sub.get("products") or {}
            if product_id in prods:
                p = prods[product_id]
                p = dict(p)
                p["_cat_id"] = cat_id
                p["_sub_id"] = sub_id
                return p
    return None

@dp.message(Command("start"))
async def cmd_start(m: Message):
    def init(s):
        if s["admin_id"] is None:
            s["admin_id"] = m.from_user.id; return "admin"
        return "ok"
    if await update_state(init) == "admin":
        await m.answer(f"👑 <b>Ты администратор!</b>\nID: <code>{m.from_user.id}</code>\n\n/panel — ссылка на панель")
    await show_categories(m.chat.id)

@dp.message(Command("shop"))
async def cmd_shop(m: Message): await show_categories(m.chat.id)

@dp.message(Command("panel"))
async def cmd_panel(m: Message):
    state, _ = await _read_state()
    if m.from_user.id != state.get("admin_id"):
        await m.answer("⛔ Доступ запрещён."); return
    owner, repo = GH_REPO.split("/")
    await m.answer(f"🖥 <b>Веб-панель</b>\n\nhttps://{owner}.github.io/{repo}/")

async def show_categories(chat_id, edit_id=None):
    state, _ = await _read_state()
    cats = state.get("categories") or {}
    if not cats:
        text = "🛒 <b>Каталог</b>\n\n📭 Пока пусто"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Пополнить звёзды", url=REF_LINK)]
        ])
    else:
        rows = []
        for cid, cat in cats.items():
            rows.append([InlineKeyboardButton(
                text=cat.get("name", cid),
                callback_data=f"cat:{cid}",
            )])
        rows.append([InlineKeyboardButton(text="⭐ Пополнить звёзды", url=REF_LINK)])
        kb = InlineKeyboardMarkup(inline_keyboard=rows)
        text = "🛒 <b>Каталог</b>\n\nВыбери раздел:"
    if edit_id:
        await bot.edit_message_text(text, chat_id, edit_id, reply_markup=kb)
    else:
        await bot.send_message(chat_id, text, reply_markup=kb)

@dp.callback_query(F.data == "shop")
async def cb_shop(c: CallbackQuery):
    await c.answer(); await show_categories(c.message.chat.id, c.message.message_id)

@dp.callback_query(F.data.startswith("cat:"))
async def cb_cat(c: CallbackQuery):
    cid = c.data.split(":",1)[1]
    state, _ = await _read_state()
    cat = (state.get("categories") or {}).get(cid)
    if not cat: await c.answer("Раздел не найден", show_alert=True); return
    subs = cat.get("subcategories") or {}
    if not subs:
        await c.answer("В разделе пока нет подразделов", show_alert=True); return
    rows = []
    for sid, sub in subs.items():
        rows.append([InlineKeyboardButton(
            text=sub.get("name", sid),
            callback_data=f"sub:{cid}:{sid}",
        )])
    rows.append([InlineKeyboardButton(text="⭐ Пополнить звёзды", url=REF_LINK)])
    rows.append([InlineKeyboardButton(text="⬅️ Назад в каталог", callback_data="shop")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    await c.message.edit_text(
        f"{esc(cat.get('name', cid))}\n\nВыбери подраздел:",
        reply_markup=kb)
    await c.answer()

@dp.callback_query(F.data.startswith("sub:"))
async def cb_sub(c: CallbackQuery):
    parts = c.data.split(":")
    if len(parts) < 3: await c.answer("Ошибка", show_alert=True); return
    cid, sid = parts[1], parts[2]
    state, _ = await _read_state()
    cat = (state.get("categories") or {}).get(cid)
    if not cat: await c.answer("Раздел не найден", show_alert=True); return
    sub = (cat.get("subcategories") or {}).get(sid)
    if not sub: await c.answer("Подраздел не найден", show_alert=True); return
    products = sub.get("products") or {}
    rows = []
    for pid, p in products.items():
        rows.append([InlineKeyboardButton(
            text=f"🛍 {p['name']} — {p['price']} ⭐",
            callback_data=f"buy:{cid}:{sid}:{pid}",
        )])
    rows.append([InlineKeyboardButton(text="⭐ Пополнить звёзды", url=REF_LINK)])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data=f"cat:{cid}")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    text = f"<b>{esc(cat.get('name', cid))}</b> → <b>{esc(sub.get('name', sid))}</b>\n\n"
    text += "Выбери товар:" if products else "📭 Товаров нет"
    await c.message.edit_text(text, reply_markup=kb)
    await c.answer()

@dp.callback_query(F.data.startswith("buy:"))
async def cb_buy(c: CallbackQuery):
    parts = c.data.split(":")
    if len(parts) < 4: await c.answer("Ошибка", show_alert=True); return
    cid, sid, pid = parts[1], parts[2], parts[3]
    state, _ = await _read_state()
    cat = (state.get("categories") or {}).get(cid) or {}
    sub = (cat.get("subcategories") or {}).get(sid) or {}
    p = (sub.get("products") or {}).get(pid)
    if not p: await c.answer("Товар недоступен", show_alert=True); return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💳 Оплатить {p['price']} ⭐", callback_data=f"pay:{cid}:{sid}:{pid}")],
        [InlineKeyboardButton(text="⭐ Пополнить звёзды", url=REF_LINK)],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data=f"sub:{cid}:{sid}")],
    ])
    await c.message.edit_text(
        f"<b>{esc(p['name'])}</b>\n\n{esc(p.get('description',''))}\n\nЦена: <b>{p['price']} ⭐</b>",
        reply_markup=kb)
    await c.answer()

@dp.callback_query(F.data.startswith("pay:"))
async def cb_pay(c: CallbackQuery):
    parts = c.data.split(":")
    if len(parts) < 4: await c.answer("Ошибка", show_alert=True); return
    cid, sid, pid = parts[1], parts[2], parts[3]
    state, _ = await _read_state()
    cat = (state.get("categories") or {}).get(cid) or {}
    sub = (cat.get("subcategories") or {}).get(sid) or {}
    p = (sub.get("products") or {}).get(pid)
    if not p: await c.answer("Товар недоступен", show_alert=True); return
    await bot.send_invoice(
        chat_id=c.message.chat.id,
        title=p["name"],
        description=p.get("description",""),
        payload=f"purchase:{cid}:{sid}:{pid}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=p["name"], amount=p["price"])],
    )
    await c.answer()

@dp.pre_checkout_query()
async def on_pcq(q: PreCheckoutQuery): await q.answer(ok=True)

@dp.message(F.successful_payment)
async def on_pay(m: Message):
    payload = m.successful_payment.invoice_payload
    parts = payload.split(":")
    cid = parts[1] if len(parts) > 1 else ""
    sid = parts[2] if len(parts) > 2 else ""
    pid = parts[3] if len(parts) > 3 else ""
    state, _ = await _read_state()
    cat = (state.get("categories") or {}).get(cid) or {}
    sub = (cat.get("subcategories") or {}).get(sid) or {}
    p = (sub.get("products") or {}).get(pid) or {"name": "Товар", "price": m.successful_payment.total_amount}
    charge_id = m.successful_payment.telegram_payment_charge_id
    def add(s):
        nid = max((x.get("id",0) for x in s["purchases"]), default=0) + 1
        s["purchases"].append({
            "id": nid, "user_id": m.from_user.id,
            "username": m.from_user.username or "", "full_name": m.from_user.full_name,
            "category_id": cid, "subcategory_id": sid,
            "product_id": pid, "product": p["name"], "price": p["price"],
            "charge_id": charge_id,
            "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "status": "pending"
        })
    await update_state(add)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐ Пополнить звёзды", url=REF_LINK)],
        [InlineKeyboardButton(text="🛒 В каталог", callback_data="shop")],
    ])
    await m.answer(
        "✅ <b>Спасибо за покупку!</b>\n\n"
        f"📦 Товар: <b>{esc(p['name'])}</b>\n"
        f"⭐ Оплачено: <b>{p['price']} звёзд</b>\n\n"
        f"Для получения товара напиши {esc(CONTACT)}",
        reply_markup=kb
    )

async def process_refunds():
    state, _ = await _read_state()
    todo = [p for p in state["purchases"] if p.get("status") == "refund_requested"]
    if not todo: return
    for p in todo:
        charge_id = p.get("charge_id")
        new_status = "refund_failed"
        if charge_id:
            try:
                ok = await bot.refund_star_payment(
                    user_id=p["user_id"],
                    telegram_payment_charge_id=charge_id)
                if ok: new_status = "refunded"
            except Exception as e:
                print(f"refund error #{p['id']}: {e}")
        def upd(s, pid=p["id"], st=new_status):
            for x in s["purchases"]:
                if x["id"] == pid: x["status"] = st; break
        await update_state(upd)
        try:
            if new_status == "refunded":
                await bot.send_message(p["user_id"],
                    f"💸 <b>Возврат средств выполнен</b>\n\n"
                    f"📦 Товар: <b>{esc(p['product'])}</b>\n"
                    f"⭐ Сумма: <b>{p['price']} звёзд</b> возвращена на баланс Telegram.")
            else:
                await bot.send_message(p["user_id"],
                    f"⚠️ Не удалось вернуть средства за «{esc(p['product'])}».\n"
                    f"Свяжись с {esc(CONTACT)}.")
        except Exception as e: print(f"refund notify #{p['id']}: {e}")

async def check_and_notify():
    state, _ = await _read_state()
    notified = set(state["notified"])
    todo = [p for p in state["purchases"] if p.get("status") == "done" and p["id"] not in notified]
    if not todo: return
    for p in todo:
        try:
            await bot.send_message(p["user_id"],
                f"✅ <b>Ваш заказ выполнен!</b>\n\n📦 Товар: <b>{esc(p['product'])}</b>\nСпасибо за покупку!")
        except Exception as e:
            print(f"notify {p['user_id']}: {e}"); continue
        def mark(s, pid=p["id"]):
            if pid not in s["notified"]: s["notified"].append(pid)
        await update_state(mark)

async def poller():
    while True:
        try:
            await process_refunds()
            await check_and_notify()
        except Exception as e: print(f"poller: {e}")
        await asyncio.sleep(30)

async def main():
    print("🚀 Bot started")
    asyncio.create_task(poller())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())