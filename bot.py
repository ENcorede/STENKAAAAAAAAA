# -*- coding: utf-8 -*-
"""
Stenka — бот с играми: Великая бойня, викторина, Бесконечные двери.
Посты удалены. Уровни считаются по победам в играх.
Приватные игры создаются для чатов (администраторы чата), команда /gameStenka в группе.

Запуск:
    pip install "aiogram>=3.13"
    export BOT_TOKEN=123:ABC
    python bot.py

Переменные: BOT_TOKEN, DB_PATH (stenka.db), BTN_ICONS=0 (отключить премиум-иконки в кнопках).
"""
import asyncio
import html
import json
import logging
import os
import random
import re
import sqlite3
import time
from datetime import datetime

from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import (TelegramAPIError, TelegramBadRequest,
                                TelegramForbiddenError, TelegramRetryAfter)
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import (BufferedInputFile, CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, LinkPreviewOptions, Message)

# ───────────────────────────── конфиг ─────────────────────────────
BOT_TOKEN = (os.getenv("BOT_TOKEN") or os.getenv("TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
             or os.getenv("API_TOKEN"))
if not BOT_TOKEN:
    raise SystemExit("Не задана переменная окружения BOT_TOKEN")
ADMINS = {6977407005, 5068550043}
DB_PATH = os.getenv("DB_PATH", "stenka.db")
BTN_ICONS = os.getenv("BTN_ICONS", "1") == "1"
NICK_MAX = 16
LEVELS = [0, 1, 3, 5, 8, 12, 17, 23, 30, 40]   # пороги по общему числу побед в играх
NL = "\n"
MENU_TTL = 600
NICK_TTL = 120
ROOM_T = 15                                     # время «в комнате» в дверях, сек
GAME_TYPES = [("battle", "Великая бойня", "sword"), ("quiz", "Викторина", "quiz"),
              ("doors", "Бесконечные двери", "game")]
GAME_NAME = {"battle": "Великая бойня", "quiz": "Викторина", "doors": "Бесконечные двери"}
WIN_COL = {"battle": "bwins", "quiz": "qwins", "doors": "dwins"}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("stenka")

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
r = Router()
NOPREV = LinkPreviewOptions(is_disabled=True)
BOT_USERNAME = ""

# ───────────────────────────── эмодзи ─────────────────────────────
# (custom_emoji_id или None, запасной символ)
E = {
    "sword": ("5454014806950429357", "⚔️"), "info": ("6028435952299413210", "ℹ️"),
    "back": ("5362072935966195148", "◀️"), "trash": ("6039522349517115015", "🗑"),
    "l1": ("5794164805065514131", "1⃣"), "l2": ("5794085322400733645", "2⃣"),
    "l3": ("5794280000383358988", "3⃣"), "l4": ("5794241397217304511", "4⃣"),
    "l5": ("5793985348446984682", "5⃣"), "l6": ("5794324702402976226", "6⃣"),
    "l7": ("5793942849745591465", "7⃣"), "l8": ("5793926687783655907", "8⃣"),
    "l9": ("5793979472931723221", "9️⃣"), "l10": ("5794375786743995258", "🔟"),
    "warn": ("5355133243773435190", "⚠️"), "brick": ("5233558825751064616", "🧱"),
    "check": ("5938252440926163756", "✅"), "cross": ("5985346521103604145", "❌"),
    "user": ("5904630315946611415", "👤"), "crown": ("5805553606635559688", "👑"),
    "up": ("6041720006973067267", "👍🏻"), "lead": ("5870921681735781843", "🏆"),
    "win": ("5463071033256848094", "🏆"), "game": ("5330100898767054648", "🎮"),
    "lock": (None, "🔒"), "rhino": (None, "🦏"),
    # бойня
    "circle": ("5465465194056525619", "⭕"), "gun": ("5454177848203951217", "🔫"),
    "grave": ("5463186335948878489", "🪦"), "clover": ("5453870826761765894", "☘️"),
    "b_rev": ("5453958478454341679", "✨"), "b_bomb": ("5226813248900187912", "💣"),
    "b_bless": ("5226893221191237996", "🙏"), "b_armor": ("5454168390685965478", "🛡"),
    "kill": ("5463274047771000031", "🏆"), "night": ("5226662903569989373", "🌙"),
    "double": ("5256047523620995497", "✨"), "boss": ("5228962845672096235", "👹"),
    "allbuff": ("5226928895189598791", "🎁"), "exec": ("5375312095346704820", "💀"),
    # викторина
    "quiz": ("5442772214657090246", "❓"), "dash": ("5253714716429151085", "➖"),
    "timer": ("5445301658336652166", "⏱"), "pts": ("5443095161838008266", "🏅"),
    "q1": ("5440788313428486222", "1️⃣"), "q2": ("5440694863530061361", "2️⃣"),
    "q3": ("5440786062865626171", "3️⃣"), "q4": ("5440598334140083637", "4️⃣"),
    "q5": ("5440668483840929879", "5️⃣"), "q6": ("5440430306429530298", "6️⃣"),
    "q7": ("5440611356480926409", "7️⃣"), "q8": ("5440437766787721521", "8️⃣"),
    "q9": ("5440367741640928800", "9️⃣"),
    # двери
    "door": ("5235742292635070162", "🚪"), "gdoor": ("5235966309539307880", "🚪"),
    "turn": ("5451732530048802485", "⏳"), "empty": ("5445388468215619925", "🌫"),
    "heart": ("5474641782526464476", "❤️"),
    "rat": ("5283220982838864517", "🐀"), "gas": ("5442711762992378909", "☠️"),
    "dark": ("5465643984955120548", "🌑"), "potion": ("5293998404404272267", "🧪"),
    "khark": ("5294421033481167772", "🧪"), "poison": ("5411512278740640309", "☠️"),
    "pancake": ("5373004843210251169", "🥞"), "dbomb": ("5469654973308476699", "💥"),
    "flower": ("5440748683765227563", "🌸"), "gift": ("5424892643760937442", "🎁"),
    "apple": ("5188617516326336097", "🍎"), "balm": ("5368338090660209672", "🩹"),
    "butterfly": ("5233695139423073957", "🦋"), "moon": ("5233185636042684750", "🌕"),
    "peacock": ("5233584247662460255", "🦚"), "seer": ("5228686859663585439", "👁"),
    "gnome": ("4945387415205315532", "🧙"), "scroll": ("5258500400918587241", "📜"),
    "vision": ("5323473579545750037", "🔮"), "titan": ("5326018884539553727", "💪"),
    "dice": ("5384474763827620477", "🎲"), "demon": ("5463335865235288297", "👿"),
    "death": ("5463250708918711044", "💀"), "dmg2": ("5373261050894370026", "⚠️"),
    "mines": ("5465265370703080100", "💣"), "shield": ("5226928895189598791", "🛡"),
    "revenge": ("5375312095346704820", "💀"), "armor_d": ("5373173798633752502", "🛡"),
    "instant": ("5463186335948878489", "🪦"), "victory": ("5373304760776541441", "🏆"),
}


def ce(name):
    i, f = E[name]
    if not i:
        return f
    return f'<tg-emoji emoji-id="{i}">{f}</tg-emoji>'


def btn(text, data, icon=None, style=None):
    kw = {}
    if icon:
        if BTN_ICONS and E[icon][0]:
            kw["icon_custom_emoji_id"] = E[icon][0]
        else:
            text = E[icon][1] + " " + text
    if style:
        kw["style"] = style
    return InlineKeyboardButton(text=text, callback_data=data, **kw)


def ubtn(text, url, icon=None):
    kw = {}
    if icon and BTN_ICONS and E[icon][0]:
        kw["icon_custom_emoji_id"] = E[icon][0]
    elif icon:
        text = E[icon][1] + " " + text
    return InlineKeyboardButton(text=text, url=url, **kw)


def kb(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[list(x) for x in rows])


def back_row(to):
    return [btn("Назад", to, "back")]


# ───────────────────────────── база данных ─────────────────────────────
con = sqlite3.connect(DB_PATH, isolation_level=None, check_same_thread=False)
con.row_factory = sqlite3.Row
con.execute("PRAGMA journal_mode=WAL")
con.executescript("""
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, username TEXT, full_name TEXT, nick TEXT, nick_l TEXT,
 banned INTEGER DEFAULT 0, warns INTEGER DEFAULT 0, active INTEGER DEFAULT 1, joined REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, status TEXT, cfg TEXT, created REAL);
CREATE TABLE IF NOT EXISTS ev_players(event_id INTEGER, user_id INTEGER, confirmed INTEGER DEFAULT 0, PRIMARY KEY(event_id,user_id));
CREATE TABLE IF NOT EXISTS ev_msgs(event_id INTEGER, user_id INTEGER, msg_id INTEGER);
CREATE INDEX IF NOT EXISTS i_evm ON ev_msgs(event_id);
CREATE TABLE IF NOT EXISTS broadcasts(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, admin INTEGER, cnt INTEGER);
CREATE TABLE IF NOT EXISTS bc_msgs(bc_id INTEGER, user_id INTEGER, msg_id INTEGER);
CREATE INDEX IF NOT EXISTS i_bcm ON bc_msgs(bc_id);
CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY, title TEXT, seen REAL);
""")
# миграции для старых баз
for _sql in ("ALTER TABLE users ADD COLUMN bwins INTEGER DEFAULT 0",
             "ALTER TABLE users ADD COLUMN qwins INTEGER DEFAULT 0",
             "ALTER TABLE users ADD COLUMN dwins INTEGER DEFAULT 0",
             "ALTER TABLE users ADD COLUMN gwins INTEGER DEFAULT 0",
             "ALTER TABLE events ADD COLUMN chat_id INTEGER DEFAULT 0",
             "ALTER TABLE events ADD COLUMN private INTEGER DEFAULT 0"):
    try:
        con.execute(_sql)
    except sqlite3.OperationalError:
        pass


def q(sql, *a):
    return con.execute(sql, a)


def one(sql, *a):
    return con.execute(sql, a).fetchone()


def allr(sql, *a):
    return con.execute(sql, a).fetchall()


def kget(k, d=None):
    x = one("SELECT value FROM kv WHERE key=?", k)
    return x[0] if x else d


def kset(k, v):
    q("INSERT OR REPLACE INTO kv VALUES(?,?)", k, str(v))


def U(uid):
    return one("SELECT * FROM users WHERE id=?", uid)


def touch(u):
    q("INSERT INTO users(id,username,full_name,joined) VALUES(?,?,?,?) "
      "ON CONFLICT(id) DO UPDATE SET username=excluded.username, full_name=excluded.full_name, active=1",
      u.id, u.username, u.full_name, time.time())


def touch_chat(chat):
    q("INSERT INTO chats(id,title,seen) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET "
      "title=excluded.title, seen=excluded.seen", chat.id, chat.title or "", time.time())


# ───────────────────────────── утилиты ─────────────────────────────
def h(s):
    return html.escape(str(s if s is not None else ""), quote=False)


def pl(n, a, b, c):
    n = abs(int(n))
    if 11 <= n % 100 <= 14:
        return c
    return a if n % 10 == 1 else b if 2 <= n % 10 <= 4 else c


def fmt_t(s):
    s = max(0, int(s))
    hh, rem = divmod(s, 3600)
    mm, ss = divmod(rem, 60)
    return f"{hh:02d}:{mm:02d}:{ss:02d}" if hh else f"{mm:02d}:{ss:02d}"


def fmt_dur(s):
    s = int(s)
    if s >= 3600 and s % 3600 == 0:
        return f"{s // 3600} ч."
    if s >= 60 and s % 60 == 0:
        return f"{s // 60} мин."
    return f"{s} сек."


def level_of(wins):
    return sum(1 for t in LEVELS if wins >= t)


def uname(row):
    if row is None:
        return "—"
    return "@" + row["username"] if row["username"] else h(row["full_name"] or row["id"])


def ulink(uid):
    row = U(uid)
    link = f"tg://openmessage?user_id={uid}"
    return f'{uname(row)} (<a href="{link}">{uid}</a>)'


def qnum(i):
    if i <= 9:
        return ce(f"q{i}")
    return ce("l10") if i == 10 else f"<b>{i}</b>"


# ───────────────────────────── отправка с лимитами ─────────────────────────────
class Limiter:
    def __init__(self, rate):
        self.interval = 1.0 / rate
        self.next = 0.0
        self.lock = asyncio.Lock()

    async def wait(self):
        async with self.lock:
            now = time.monotonic()
            t = max(now, self.next)
            self.next = t + self.interval
        if t > now:
            await asyncio.sleep(t - now)


LIM = Limiter(27)


async def safe(fn, *a, _uid=None, **kw):
    for _ in range(4):
        await LIM.wait()
        try:
            return await fn(*a, **kw)
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
        except TelegramForbiddenError:
            if _uid:
                q("UPDATE users SET active=0 WHERE id=?", _uid)
            return None
        except TelegramBadRequest as e:
            s = str(e)
            if "not modified" not in s and "not found" not in s:
                log.warning("BadRequest %s: %s", getattr(fn, "__name__", fn), s[:300])
            return None
        except TelegramAPIError as e:
            log.warning("API error: %s", e)
            return None
        except Exception as e:
            log.warning("Error: %s", e)
            await asyncio.sleep(1)
    return None


async def send(uid, text, markup=None, **kw):
    return await safe(bot.send_message, uid, text, reply_markup=markup,
                      link_preview_options=NOPREV, _uid=uid, **kw)


async def send_chat(chat_id, text, markup=None):
    return await safe(bot.send_message, chat_id, text, reply_markup=markup, link_preview_options=NOPREV)


async def send_emoji_then(uid, key, text, markup=None):
    """Сначала отдельным сообщением идёт эмодзи, потом — текст."""
    await send(uid, ce(key))
    return await send(uid, text, markup)


async def edit_p(uid, mid, text, markup=None):
    if not mid:
        return
    await safe(bot.edit_message_text, text=text, chat_id=uid, message_id=mid, reply_markup=markup,
               link_preview_options=NOPREV, _uid=uid)


async def notify_admins(text, markup=None):
    for a in ADMINS:
        await send(a, text, markup)


async def is_chat_admin(chat_id, uid):
    if uid in ADMINS:
        return True
    try:
        m = await bot.get_chat_member(chat_id, uid)
        return m.status in ("administrator", "creator")
    except Exception:
        return False


# ───────────────────────────── состояния в памяти ─────────────────────────────
NICKWAIT = {}   # uid -> (chat, msg_id, ts)
MENU = {}       # uid -> {msg_id: ts}
NEW = set()     # новые пользователи, ещё не нажавшие /start
ASTATE = {}     # uid -> состояние ввода (админ-панель или мастер приватной игры)
PANEL = {}      # uid -> (chat, msg_id)
WIN = {}        # uid -> (event_id, until) подтверждение победителя
GAMES = {}      # eid -> состояние идущей игры
ANN_COUNT = {}


def menu_touch(uid, mid):
    MENU.setdefault(uid, {})[mid] = time.time()


def menu_alive(uid, mid):
    t = MENU.get(uid, {}).get(mid)
    return bool(t and time.time() - t < MENU_TTL)


def alive_ids(g):
    return [u for u, p in g["players"].items() if p["alive"]]


def player_game(uid):
    for g in GAMES.values():
        p = g["players"].get(uid)
        if p and p["alive"] and not p.get("left"):
            return g
    return None


def newp(name, un):
    return dict(name=name, uname=un, alive=True, left=False, hp=3, maxhp=3,
                buffs=set(), met=set(), wiz=False, score=0, ans=None, mid=None, pts=0,
                last=None, key=False, doors_n=3, gold_bonus=0, dark=False, vision=False,
                danger=None, shield=0, armor=False, dmg2=False, pick=None, doors=[],
                mg=None, mg_mid=None, door_mid=None, deadline=0, bag=[])


# ───────────────────────────── тексты и меню ─────────────────────────────
def main_text():
    return (f"{ce('brick')} <b>Главное меню Stenka</b>\n\n"
            f"{ce('game')} Играйте в бойни, викторины и «Бесконечные двери», "
            f"зарабатывайте победы и растите в уровнях.")


def main_kb():
    return kb([btn("Игры", "m:games", "game")],
              [btn("Приватная игра для чата", "m:priv", "lock")],
              [btn("Лидеры", "m:lead", "lead")],
              [btn("Уровень", "m:lvl", "crown")],
              [btn("Игровой ник", "m:nick", "sword")])


def games_text():
    return (f"{ce('game')} <b>Игры</b>\n\n"
            f"{ce('sword')} <b>Великая бойня</b> — выживает один.\n"
            f"{ce('quiz')} <b>Викторина</b> — отвечайте быстрее всех.\n"
            f"{ce('game')} <b>Бесконечные двери</b> — выбирайте двери и не потеряйте сердца.\n\n"
            f"{ce('info')} Публичные игры создаёт администрация. Чтобы играть, нужен игровой ник. "
            f"Приватную игру для своего чата можно создать в главном меню.")


def leaders_text():
    def top(col):
        rows = allr(f"SELECT nick, full_name, {col} w FROM users WHERE {col}>0 ORDER BY {col} DESC, id LIMIT 3")
        if not rows:
            return "Пока нет победителей"
        return NL.join(f"{i}. {h(x['nick'] or x['full_name'])} — {x['w']} {pl(x['w'], 'победа', 'победы', 'побед')}"
                       for i, x in enumerate(rows, 1))
    return (f"{ce('lead')} <b>Лидеры</b>\n\n{ce('allbuff')} <b>Великая бойня</b>\n{top('bwins')}\n\n"
            f"{ce('quiz')} <b>Викторина</b>\n{top('qwins')}\n\n"
            f"{ce('game')} <b>Бесконечные двери</b>\n{top('dwins')}")


def lvl_text(wins):
    lv = level_of(wins)
    if lv < len(LEVELS):
        need = LEVELS[lv] - wins
        nxt = f"До следующего уровня {need} {pl(need, 'победа', 'победы', 'побед')}"
    else:
        nxt = "Вы достигли максимального уровня"
    return (f"{ce('crown')} <b>Мой уровень</b>\n\nТекущий уровень: {ce('l' + str(lv))}\n"
            f"Побед в играх: {wins}\n{nxt}\n\n"
            f"{ce('info')} Уровень растёт за победы в любых играх (публичных и приватных).")


def nick_text(row, note=None):
    cur = h(row["nick"]) if row["nick"] else "не задан"
    t = (f"{ce('sword')} <b>Игровой ник</b>\n\nТекущий ник: <b>{cur}</b>\n\n"
         f"{ce('info')} Ник используется в играх. Отправьте новый ник сообщением — до {NICK_MAX} символов.")
    if note:
        t += f"\n\n{note}"
    return t


def nick_kb(row):
    rows = []
    if row["nick"]:
        rows.append([btn("Удалить ник", "m:nickdel", "trash")])
    rows.append(back_row("m:main"))
    return kb(*rows)


async def show(cb, text, markup):
    try:
        await cb.message.edit_text(text, reply_markup=markup, link_preview_options=NOPREV)
    except TelegramBadRequest as e:
        if "not modified" in str(e):
            return
        await send(cb.message.chat.id, text, markup)


def exit_kb(prefix="bt"):
    return kb([btn("Выйти из игры", f"{prefix}:exit", "cross", "danger")])


# ───────────────────────────── middleware ─────────────────────────────
class Gate(BaseMiddleware):
    async def __call__(self, handler, event, data):
        u = event.from_user
        if not u or u.is_bot:
            return
        is_cb = isinstance(event, CallbackQuery)
        msg = event.message if is_cb else event
        chat = msg.chat if msg else None
        if chat is None:
            return
        if chat.type != "private":
            if chat.type in ("group", "supergroup") and not is_cb:
                touch_chat(chat)
                return await handler(event, data)
            if is_cb:
                d = event.data or ""
                if d.startswith(("ev:j:", "ev:go:")):
                    return await handler(event, data)
                return await event.answer()
            return
        if U(u.id) is None:
            NEW.add(u.id)
        touch(u)
        row = U(u.id)
        adm = u.id in ADMINS
        if row["banned"] and not adm:
            if is_cb:
                await event.answer("⛔ Вы заблокированы в боте", show_alert=True)
            else:
                await send(u.id, f"{ce('cross')} Вы заблокированы в боте.")
            return
        g = player_game(u.id)
        if g and g["type"] in ("battle", "doors") and not (adm and u.id in ASTATE):
            d = (event.data or "") if is_cb else ""
            allowed = is_cb and d.split(":")[0] in ("bt", "dr", "mg", "ev", "qz")
            if not allowed:
                if is_cb:
                    await event.answer("Вы в игре", show_alert=False)
                else:
                    await send(u.id, f"{ce('sword')} Вы участвуете в игре «{GAME_NAME[g['type']]}». "
                                     f"Меню сейчас недоступно.",
                               exit_kb("bt" if g["type"] == "battle" else "dr"))
                return
        return await handler(event, data)


dp.message.outer_middleware(Gate())
dp.callback_query.outer_middleware(Gate())


# ───────────────────────────── команды и меню ─────────────────────────────
@r.message(CommandStart())
async def cmd_start(m: Message, command: CommandObject):
    uid = m.from_user.id
    if m.chat.type != "private":
        return
    NICKWAIT.pop(uid, None)
    arg = (command.args or "").strip()
    if arg.startswith("cfg_"):  # мастер приватной игры из группы
        parts = arg.split("_")
        if len(parts) == 3 and parts[1] in WIZ_TYPES and re.fullmatch(r"-?\d+", parts[2]):
            chat_id = int(parts[2])
            if not await is_chat_admin(chat_id, uid):
                return await send(uid, f"{ce('cross')} Вы не администратор этого чата.")
            return await start_private_wizard(uid, parts[1], chat_id, None)
    s = await safe(m.answer, main_text(), reply_markup=main_kb(), _uid=uid)
    if s:
        menu_touch(uid, s.message_id)
    if arg.startswith("ev_") and arg[3:].isdigit():
        NEW.discard(uid)
        eid = int(arg[3:])
        ev = one("SELECT id, status FROM events WHERE id=?", eid)
        if not ev or ev["status"] != "registration":
            await send(uid, f"{ce('info')} Сейчас нельзя вступить в событие.")
        else:
            a = await send(uid, ann_text(eid), join_kb(eid))
            if a:
                q("INSERT INTO ev_msgs VALUES(?,?,?)", eid, uid, a.message_id)
    elif uid in NEW:
        NEW.discard(uid)
        ev = one("SELECT id FROM events WHERE status='registration' AND private=0")
        if ev:
            a = await send(uid, ann_text(ev["id"]), join_kb(ev["id"]))
            if a:
                q("INSERT INTO ev_msgs VALUES(?,?,?)", ev["id"], uid, a.message_id)


@r.callback_query(F.data.startswith("m:"))
async def menu(cb: CallbackQuery):
    uid = cb.from_user.id
    act = cb.data[2:]
    if not menu_alive(uid, cb.message.message_id):
        await cb.answer("Меню устарело — нажмите /start", show_alert=True)
        return await safe(cb.message.edit_text, f"{ce('info')} Меню устарело. Нажмите /start.", reply_markup=None)
    menu_touch(uid, cb.message.message_id)
    if act != "nick":
        NICKWAIT.pop(uid, None)
    row = U(uid)
    await cb.answer()
    if act == "main":
        await show(cb, main_text(), main_kb())
    elif act == "games":
        await show(cb, games_text(), kb(back_row("m:main")))
    elif act == "lead":
        await show(cb, leaders_text(), kb(back_row("m:main")))
    elif act == "lvl":
        await show(cb, lvl_text(row["gwins"]), kb(back_row("m:main")))
    elif act == "nick":
        NICKWAIT[uid] = (cb.message.chat.id, cb.message.message_id, time.time())
        await show(cb, nick_text(row), nick_kb(row))
    elif act == "nickdel":
        q("UPDATE users SET nick=NULL, nick_l=NULL WHERE id=?", uid)
        row = U(uid)
        NICKWAIT[uid] = (cb.message.chat.id, cb.message.message_id, time.time())
        await show(cb, nick_text(row, f"{ce('check')} Ник удалён."), nick_kb(row))
    elif act == "priv":
        await priv_chats_menu(cb)


async def priv_chats_menu(cb):
    uid = cb.from_user.id
    rows = []
    for c in allr("SELECT id, title FROM chats ORDER BY seen DESC LIMIT 40"):
        if len(rows) >= 10:
            break
        if await is_chat_admin(c["id"], uid):
            rows.append([btn(c["title"] or str(c["id"])[:30], f"pc:{c['id']}", "user")])
    if not rows:
        text = (f"{ce('lock')} Приватная игра создаётся для чата, где вы администратор и где есть бот.\n\n"
                f"Добавьте бота в чат и напишите там /gameStenka, либо дождитесь, пока бот увидит ваш чат.")
    else:
        text = f"{ce('lock')} <b>Приватная игра</b>\n\nВыберите чат, где вы администратор:"
    await show(cb, text, kb(*rows, back_row("m:main")))


@r.callback_query(F.data.startswith("pc:"))
async def priv_pick_chat(cb: CallbackQuery):
    uid = cb.from_user.id
    chat_id = int(cb.data.split(":")[1])
    if not await is_chat_admin(chat_id, uid):
        return await cb.answer("Вы не администратор этого чата", show_alert=True)
    await cb.answer()
    rows = [[btn(name, f"pt:{chat_id}:{t}", icon)] for t, name, icon in GAME_TYPES]
    await show(cb, f"{ce('lock')} Какую приватную игру создать?", kb(*rows, back_row("m:priv")))


@r.callback_query(F.data.startswith("pt:"))
async def priv_pick_type(cb: CallbackQuery):
    uid = cb.from_user.id
    _, chat_id, t = cb.data.split(":")
    chat_id = int(chat_id)
    if not await is_chat_admin(chat_id, uid):
        return await cb.answer("Вы не администратор этого чата", show_alert=True)
    await cb.answer()
    PANEL[uid] = (cb.message.chat.id, cb.message.message_id)
    await start_private_wizard(uid, t, chat_id, (cb.message.chat.id, cb.message.message_id))


@r.callback_query(F.data.startswith("pp:"))
async def priv_publish(cb: CallbackQuery):
    uid = cb.from_user.id
    eid = int(cb.data.split(":")[1])
    ev = one("SELECT * FROM events WHERE id=?", eid)
    if not ev or ev["status"] != "draft" or not ev["private"]:
        return await cb.answer("Уже опубликовано или не найдено", show_alert=True)
    if not await is_chat_admin(ev["chat_id"], uid):
        return await cb.answer("Нет прав", show_alert=True)
    await cb.answer()
    err = await launch_event(eid)
    if err:
        return await safe(cb.message.edit_text, f"{ce('info')} {err}", reply_markup=None)
    await safe(cb.message.edit_text, f"{ce('check')} Игра опубликована в чате. Участники нажимают «Участвовать» там же.",
               reply_markup=None)


@r.message(F.chat.type == "private", F.text.regexp(re.compile(r"^/gamestenka", re.I)))
async def gamestenka_private(m: Message):
    await send(m.from_user.id, f"{ce('info')} Команда /gameStenka работает в группе, где вы администратор.")


@r.message(F.chat.type.in_({"group", "supergroup"}), F.text.regexp(re.compile(r"^/gamestenka(@\w+)?\b", re.I)))
async def cmd_game_stenka(m: Message):
    touch_chat(m.chat)
    if not await is_chat_admin(m.chat.id, m.from_user.id):
        return await m.reply("Команда доступна только администраторам чата.")
    rows = [[ubtn(name, f"https://t.me/{BOT_USERNAME}?start=cfg_{t}_{m.chat.id}", icon)]
            for t, name, icon in GAME_TYPES]
    await m.reply(f"{ce('game')} <b>Созыв игры в этом чате</b>\n\nВыберите игру. Настройка откроется в личке бота, "
                  f"после этого игру можно опубликовать здесь.",
                  reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def get_nick_ok(uid):
    return bool(U(uid) and U(uid)["nick"])


# ───────────────────────────── ник ─────────────────────────────
async def nick_input(m: Message):
    uid = m.from_user.id
    chat, mid, _ts = NICKWAIT[uid]
    t = (m.text or "").strip()
    err = None
    if not m.text:
        err = "Отправьте ник текстом."
    elif not (1 <= len(t) <= NICK_MAX):
        err = f"Ник должен быть от 1 до {NICK_MAX} символов (сейчас {len(t)})."
    elif "\n" in t or t.startswith("/"):
        err = "Ник должен быть в одну строку и не начинаться с «/»."
    elif one("SELECT 1 FROM users WHERE nick_l=? AND id!=?", t.casefold(), uid):
        err = "Этот ник уже занят, придумайте другой."
    await safe(m.delete)
    row = U(uid)
    if err:
        note = f"{ce('warn')} {err}"
    else:
        q("UPDATE users SET nick=?, nick_l=? WHERE id=?", t, t.casefold(), uid)
        row = U(uid)
        note = f"{ce('check')} Ник сохранён."
        NICKWAIT[uid] = (chat, mid, time.time())
    try:
        await bot.edit_message_text(nick_text(row, note), chat_id=chat, message_id=mid,
                                    reply_markup=nick_kb(row), link_preview_options=NOPREV)
    except TelegramBadRequest:
        pass


# ───────────────────────────── админ-панель ─────────────────────────────
STATUS_RU = {"draft": "черновик", "registration": "идёт регистрация", "running": "идёт",
             "finished": "завершено", "cancelled": "отменено", "aborted": "прервано"}


def panel_text():
    n = one("SELECT COUNT(*) c, COALESCE(SUM(active),0) a FROM users")
    return (f"🛠 <b>Админ-панель Stenka</b>\n\nПользователей: {n['c']} (активных: {n['a']})")


def panel_kb():
    return kb([btn("📢 Рассылка", "a:bc"), btn("↩️ Отозвать рассылку", "a:rv")],
              [btn("✉️ Написать пользователю", "a:dm"), btn("👤 Пользователь", "a:us")],
              [btn("⚔️ Бойня", "a:ev:new:battle"), btn("❓ Викторина", "a:ev:new:quiz"),
               btn("🚪 Двери", "a:ev:new:doors")],
              [btn("📋 Все события", "a:ev")],
              [btn("💾 База данных", "a:db")],
              [btn("Закрыть", "a:x", "cross")])


async def edit_panel(aid, text, markup=None):
    chat, mid = PANEL.get(aid, (aid, None))
    if mid:
        try:
            await bot.edit_message_text(text, chat_id=chat, message_id=mid, reply_markup=markup,
                                        link_preview_options=NOPREV)
            return
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return
    s = await send(aid, text, markup)
    if s:
        PANEL[aid] = (s.chat.id, s.message_id)


async def ask(aid, kind, text, **extra):
    ASTATE[aid] = dict(kind=kind, **extra)
    await edit_panel(aid, text, kb([btn("Отмена", "a:home", "back")]))


def resolve(txt):
    t = txt.strip().lstrip("@")
    if t.isdigit():
        q("INSERT OR IGNORE INTO users(id,joined) VALUES(?,?)", int(t), time.time())
        return int(t)
    x = one("SELECT id FROM users WHERE lower(username)=lower(?)", t)
    return x["id"] if x else None


def card(t):
    x = U(t)
    ban = x["banned"]
    lines = [f"👤 <b>{uname(x)}</b> (<code>{t}</code>)",
             f"Ник: {h(x['nick']) if x['nick'] else '—'}",
             f"Уровень: {level_of(x['gwins'])} · Побед: бойни {x['bwins']}, викторины {x['qwins']}, двери {x['dwins']}",
             f"Бан: {'да' if ban else 'нет'} · Предупреждений: {x['warns']}"]
    markup = kb(
        [btn("Разбанить" if ban else "⛔ Забанить навсегда", f"a:u:{'unban' if ban else 'ban'}:{t}")],
        [btn("Предупредить", f"a:u:w:{t}")],
        back_row("a:home"))
    return NL.join(lines), markup


async def show_card(aid, t):
    text, markup = card(t)
    await edit_panel(aid, text, markup)


@r.message(F.chat.type == "private", Command_like := F.text.regexp(re.compile(r"^/panel")))
async def cmd_panel(m: Message):
    aid = m.from_user.id
    if aid not in ADMINS:
        return
    ASTATE.pop(aid, None)
    s = await m.answer(panel_text(), reply_markup=panel_kb())
    PANEL[aid] = (s.chat.id, s.message_id)


@r.message(F.chat.type == "private", F.text.regexp(re.compile(r"^/(battle|quiz|doors|events)\b")))
async def cmd_event(m: Message):
    aid = m.from_user.id
    if aid not in ADMINS:
        return
    ASTATE.pop(aid, None)
    cmd = m.text.split()[0][1:].split("@")[0].lower()
    s = await m.answer("⏳")
    PANEL[aid] = (s.chat.id, s.message_id)
    if cmd == "events":
        await admin_event_cb(aid, ["a", "ev"])
    else:
        await admin_event_cb(aid, ["a", "ev", "new", {"battle": "battle", "quiz": "quiz", "doors": "doors"}[cmd]])


def export_db():
    data = {"version": 2, "exported": time.time(),
            "users": [dict(x) for x in allr("SELECT * FROM users")],
            "kv": {x["key"]: x["value"] for x in allr("SELECT * FROM kv")},
            "events": [dict(x) for x in allr("SELECT * FROM events")],
            "ev_players": [dict(x) for x in allr("SELECT * FROM ev_players")],
            "chats": [dict(x) for x in allr("SELECT * FROM chats")]}
    return json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")


def import_db(raw):
    d = json.loads(raw.decode("utf-8"))
    con.execute("BEGIN")
    try:
        for tbl in ("users", "events", "ev_players", "chats"):
            cols = [c[1] for c in con.execute(f"PRAGMA table_info({tbl})")]
            for row in d.get(tbl, []):
                ks = [k for k in row if k in cols]
                con.execute(f"INSERT OR REPLACE INTO {tbl}({','.join(ks)}) VALUES({','.join('?' * len(ks))})",
                            [row[k] for k in ks])
        for k, v in d.get("kv", {}).items():
            con.execute("INSERT OR REPLACE INTO kv VALUES(?,?)", (k, v))
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return len(d.get("users", []))


async def run_broadcast(aid, src_chat, src_mid):
    ids = [x["id"] for x in allr("SELECT id FROM users WHERE active=1 AND banned=0")]
    bid = q("INSERT INTO broadcasts(ts,admin,cnt) VALUES(?,?,?)", time.time(), aid, 0).lastrowid
    ok = 0
    for i in range(0, len(ids), 30):
        res = await asyncio.gather(*[safe(bot.copy_message, u, src_chat, src_mid, _uid=u) for u in ids[i:i + 30]],
                                   return_exceptions=True)
        for u, mm in zip(ids[i:i + 30], res):
            if mm and not isinstance(mm, Exception):
                ok += 1
                q("INSERT INTO bc_msgs VALUES(?,?,?)", bid, u, mm.message_id)
    q("UPDATE broadcasts SET cnt=? WHERE id=?", ok, bid)
    await safe(bot.delete_message, src_chat, src_mid)
    await edit_panel(aid, f"✅ Рассылка #{bid} отправлена: {ok} из {len(ids)}.", kb(back_row("a:home")))


@r.callback_query(F.data.startswith("a:"))
async def admin_cb(cb: CallbackQuery):
    aid = cb.from_user.id
    p = cb.data.split(":")
    sec = p[1]
    if sec == "wz":  # мастер настройки: доступен и администратору, и мастеру приватной игры
        await cb.answer()
        return await wiz_cb(aid, p)
    if aid not in ADMINS:
        await cb.answer()
        return
    PANEL[aid] = (cb.message.chat.id, cb.message.message_id)
    await cb.answer()
    if sec == "home":
        ASTATE.pop(aid, None)
        await edit_panel(aid, panel_text(), panel_kb())
    elif sec == "x":
        ASTATE.pop(aid, None)
        await safe(cb.message.delete)
    elif sec == "bc":
        await ask(aid, "bc", "📢 <b>Рассылка</b>\n\nОтправьте сообщение (текст, фото, видео и т.д.) — оно уйдёт всем пользователям бота.")
    elif sec == "bcgo":
        st = ASTATE.pop(aid, None)
        if st and st.get("kind") == "bc_ok":
            await edit_panel(aid, "⏳ Рассылка идёт…")
            asyncio.create_task(run_broadcast(aid, *st["src"]))
    elif sec == "rv":
        rows = allr("SELECT * FROM broadcasts ORDER BY id DESC LIMIT 8")
        if not rows:
            await edit_panel(aid, "Рассылок пока не было.", kb(back_row("a:home")))
            return
        btns = [[btn(f"#{x['id']} · {datetime.fromtimestamp(x['ts']).strftime('%d.%m %H:%M')} · {x['cnt']} сообщ.",
                     f"a:rvd:{x['id']}")] for x in rows]
        await edit_panel(aid, "↩️ <b>Какую рассылку отозвать?</b>", kb(*btns, back_row("a:home")))
    elif sec == "rvd":
        bid = int(p[2])
        rows = allr("SELECT user_id,msg_id FROM bc_msgs WHERE bc_id=?", bid)
        await edit_panel(aid, f"⏳ Отзываю рассылку #{bid}…")
        for i in range(0, len(rows), 30):
            await asyncio.gather(*[safe(bot.delete_message, x["user_id"], x["msg_id"]) for x in rows[i:i + 30]],
                                 return_exceptions=True)
        q("DELETE FROM bc_msgs WHERE bc_id=?", bid)
        q("DELETE FROM broadcasts WHERE id=?", bid)
        await edit_panel(aid, f"✅ Рассылка #{bid} отозвана ({len(rows)} сообщ.).", kb(back_row("a:home")))
    elif sec == "dm":
        await ask(aid, "dm_t", "✉️ <b>Написать пользователю</b>\n\nОтправьте @юзернейм или ID получателя.")
    elif sec == "us":
        await ask(aid, "us_t", "👤 <b>Пользователь</b>\n\nОтправьте @юзернейм или ID.")
    elif sec == "db":
        await edit_panel(aid, "💾 <b>База данных</b>\n\nСохраняются настройки, победы, наказания и события.",
                         kb([btn("📤 Скачать .txt", "a:dbx")], [btn("📥 Импортировать .txt", "a:dbi")], back_row("a:home")))
    elif sec == "dbx":
        name = f"stenka_db_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        await safe(bot.send_document, aid, BufferedInputFile(export_db(), filename=name), caption="💾 Резервная копия")
    elif sec == "dbi":
        await ask(aid, "import", "📥 Отправьте файл .txt из экспорта. Данные объединятся с текущими.")
    elif sec == "u":
        await admin_user_cb(aid, p)
    elif sec == "ev":
        await admin_event_cb(aid, p)


async def admin_user_cb(aid, p):
    op, t = p[2], int(p[3])
    arg = p[4] if len(p) > 4 else None
    if op == "ban":
        await do_ban(t, True)
    elif op == "unban":
        await do_ban(t, False)
    elif op == "w":
        await do_warn(t, arg)
    await show_card(aid, t)


async def do_ban(uid, on):
    q("INSERT OR IGNORE INTO users(id,joined) VALUES(?,?)", uid, time.time())
    q("UPDATE users SET banned=? WHERE id=?", 1 if on else 0, uid)
    await send(uid, f"{ce('cross')} Вы заблокированы в боте." if on else f"{ce('check')} Вы разблокированы. Нажмите /start")


async def do_warn(uid, kind=None):
    q("UPDATE users SET warns=warns+1 WHERE id=?", uid)
    await send(uid, f"{ce('info')} На вас поступило предупреждение. Соблюдайте правила игр.")


# ───────────────────────────── события: мастер настройки ─────────────────────────────
BATTLE_STEPS = [
    dict(k="title", t="text", p="Название события (видно только администраторам)"),
    dict(k="min_level", t="int", p="Минимальный уровень для участия (1–10)", d=1, lo=1, hi=10),
    dict(k="max_players", t="int", p="Максимум участников. 0 — без лимита. При наборе лимита бойня стартует сразу", d=0, lo=0, hi=100000),
    dict(k="wait_min", t="int", p="Через сколько минут после публикации старт. 0 — не по времени", d=10, lo=0, hi=10080),
    dict(k="interval", t="int", p="Время между раундами, секунд (минимум 20, максимум 300)", d=20, lo=20, hi=300),
    dict(k="cond", t="opt", p="Дополнительные условия (текст для участников)"),
]
QUIZ_STEPS = [
    dict(k="title", t="text", p="Название викторины (видно только администраторам)"),
    dict(k="min_level", t="int", p="Минимальный уровень для участия (1–10)", d=1, lo=1, hi=10),
    dict(k="max_players", t="int", p="Максимум участников. 0 — без лимита. При наборе лимита викторина стартует сразу", d=0, lo=0, hi=100000),
    dict(k="wait_min", t="int", p="Через сколько минут после публикации старт. 0 — не по времени", d=10, lo=0, hi=10080),
    dict(k="qtime", t="int", p="Время на каждый вопрос, секунд (5–120)", d=20, lo=5, hi=120),
    dict(k="cond", t="opt", p="Дополнительные условия (текст для участников)"),
]
DOORS_STEPS = [
    dict(k="title", t="text", p="Название игры (видно только администраторам)"),
    dict(k="min_level", t="int", p="Минимальный уровень для участия (1–10)", d=1, lo=1, hi=10),
    dict(k="max_players", t="int", p="Максимум участников. 0 — без лимита", d=0, lo=0, hi=100000),
    dict(k="wait_min", t="int", p="Через сколько минут после публикации старт. 0 — не по времени", d=10, lo=0, hi=10080),
    dict(k="round", t="int", p="Время на выбор двери, секунд (от 5 до 25)", d=15, lo=5, hi=25),
    dict(k="cond", t="opt", p="Дополнительные условия (текст для участников)"),
]
WIZ_TYPES = {"battle", "quiz", "doors"}
LAB = {"title": "Название", "min_level": "Мин. уровень", "max_players": "Макс. участников",
       "wait_min": "Старт через (мин)", "interval": "Пауза между раундами (сек)",
       "qtime": "Время на вопрос (сек)", "round": "Время на ход (сек)", "cond": "Доп. условия"}
STEPS = {"battle": BATTLE_STEPS, "quiz": QUIZ_STEPS, "doors": DOORS_STEPS}


def ev_card(eid):
    ev = one("SELECT * FROM events WHERE id=?", eid)
    if not ev:
        return "Событие не найдено", kb(back_row("a:ev"))
    c = json.loads(ev["cfg"])
    cnt = one("SELECT COUNT(*) c FROM ev_players WHERE event_id=?", eid)["c"]
    icon = {"battle": "⚔️", "quiz": "❓", "doors": "🚪"}[ev["type"]]
    L = [f"{icon} {GAME_NAME[ev['type']]} #{eid} — <b>{h(c.get('title'))}</b>",
         f"Статус: {STATUS_RU.get(ev['status'], ev['status'])} · Участников: {cnt}"
         + (" · приватная (чат " + str(ev['chat_id']) + ")" if ev["private"] else ""),
         f"Мин. уровень: {c['min_level']} · Макс. участников: {c['max_players'] or '∞'}",
         f"Старт через: {str(c['wait_min']) + ' мин' if c['wait_min'] else 'не по времени'}"]
    if ev["type"] == "battle":
        L.append(f"Пауза между раундами: {c['interval']} сек")
    elif ev["type"] == "quiz":
        L.append(f"Вопросов: {len(c.get('questions', []))} · Время на вопрос: {c['qtime']} сек")
    else:
        L.append(f"Время на ход: {c['round']} сек")
    if c.get("cond"):
        L.append(f"Условия: {h(c['cond'])}")
    st = ev["status"]
    if st == "registration" and not ev["private"] and BOT_USERNAME:
        L.append(f"🔗 Ссылка-приглашение:\n<code>https://t.me/{BOT_USERNAME}?start=ev_{eid}</code>")
    rows = []
    if st == "draft":
        if ev["type"] == "quiz":
            rows.append([btn("📥 Импорт вопросов от ИИ", f"a:ev:ei:{eid}")])
        if ev["private"]:
            rows.append([btn("📣 Опубликовать в чате", f"pp:{eid}")])
        else:
            rows.append([btn("🚀 Запустить (разослать созыв)", f"a:ev:go:{eid}")])
        rows.append([btn("✏️ Редактировать", f"a:ev:ed:{eid}"), btn("Удалить", f"a:ev:del:{eid}", "trash", "danger")])
    elif st == "registration":
        if not ev["private"]:
            rows += [[btn("📣 Доп. созыв", f"a:ev:re:{eid}")], [btn("▶️ Начать сейчас", f"a:ev:now:{eid}")]]
        rows += [[btn("⛔ Отменить событие", f"a:ev:stop:{eid}")]]
    elif st == "running":
        rows += [[btn("⛔ Остановить", f"a:ev:stop:{eid}")]]
    else:
        rows += [[btn("Удалить", f"a:ev:del:{eid}", "trash", "danger")]]
    rows.append([btn("🔄 Обновить", f"a:ev:o:{eid}")])
    rows.append(back_row("a:ev"))
    return NL.join(L), kb(*rows)


async def show_event(aid, eid):
    t, m = ev_card(eid)
    await edit_panel(aid, t, m)


async def admin_event_cb(aid, p):
    op = p[2] if len(p) > 2 else None
    if op is None:
        ASTATE.pop(aid, None)
        rows = allr("SELECT * FROM events ORDER BY id DESC LIMIT 10")
        btns = [[btn(f"#{x['id']} {json.loads(x['cfg']).get('title', '')[:20]} · {STATUS_RU.get(x['status'])}",
                     f"a:ev:o:{x['id']}")] for x in rows]
        await edit_panel(aid, "📋 <b>События</b>", kb(*btns, [btn("⚔️", "a:ev:new:battle"), btn("❓", "a:ev:new:quiz"),
                                                              btn("🚪", "a:ev:new:doors")], back_row("a:home")))
        return
    if op == "new":
        t = p[3]
        ASTATE[aid] = dict(kind="wiz", etype=t, eid=None, i=0, cfg={}, single=None, qstage=None, chat=None)
        await wiz_show(aid)
        return
    eid = int(p[3])
    ev = one("SELECT * FROM events WHERE id=?", eid)
    if not ev:
        await edit_panel(aid, "Событие не найдено.", kb(back_row("a:ev")))
        return
    if op == "o":
        await show_event(aid, eid)
    elif op == "del":
        if ev["status"] in ("registration", "running"):
            await edit_panel(aid, "Сначала остановите событие.", kb(back_row("a:ev")))
            return
        q("DELETE FROM events WHERE id=?", eid)
        q("DELETE FROM ev_players WHERE event_id=?", eid)
        q("DELETE FROM ev_msgs WHERE event_id=?", eid)
        await edit_panel(aid, "🗑 Событие удалено.", kb(back_row("a:ev")))
    elif op == "go":
        res = await launch_event(eid)
        if res:
            await edit_panel(aid, res, kb(back_row("a:ev")))
        else:
            await show_event(aid, eid)
    elif op == "re":
        if ev["status"] == "registration" and not ev["private"]:
            asyncio.create_task(announce_public(eid, True))
        await show_event(aid, eid)
    elif op == "now":
        asyncio.create_task(start_event(eid))
        await asyncio.sleep(0.5)
        await show_event(aid, eid)
    elif op == "stop":
        await stop_event(eid)
        await show_event(aid, eid)
    elif op == "ed":
        if ev["status"] != "draft":
            await edit_panel(aid, "Редактировать можно только черновик.", kb(back_row(f"a:ev:o:{eid}")))
            return
        c = json.loads(ev["cfg"])
        rows = [[btn(f"{LAB[s['k']]}: {c.get(s['k'])}"[:60], f"a:ev:ef:{eid}:{s['k']}")] for s in STEPS[ev["type"]]]
        if ev["type"] == "quiz":
            rows.append([btn("❓ Пересоздать вопросы", f"a:ev:eq:{eid}")])
        rows.append(back_row(f"a:ev:o:{eid}"))
        await edit_panel(aid, "✏️ Что изменить?", kb(*rows))
    elif op == "ef":
        key = p[4]
        c = json.loads(ev["cfg"])
        steps = [s for s in STEPS[ev["type"]] if s["k"] == key]
        ASTATE[aid] = dict(kind="wiz", etype=ev["type"], eid=eid, i=0, cfg=c, single=key, steps=steps,
                           qstage=None, chat=None)
        await wiz_show(aid)
    elif op == "ei":
        if ev["status"] != "draft" or ev["type"] != "quiz":
            await edit_panel(aid, "Импорт доступен только для черновика викторины.", kb(back_row(f"a:ev:o:{eid}")))
            return
        c = json.loads(ev["cfg"])
        c.setdefault("questions", [])
        ASTATE[aid] = dict(kind="wiz", etype="quiz", eid=eid, i=0, cfg=c, single="questions", qstage="imp", chat=None)
        await wiz_show(aid)
    elif op == "eq":
        c = json.loads(ev["cfg"])
        c["questions"] = []
        ASTATE[aid] = dict(kind="wiz", etype="quiz", eid=eid, i=0, cfg=c, single="questions", qstage="q", chat=None)
        await wiz_show(aid)


async def start_private_wizard(uid, etype, chat_id, msg_ref):
    if msg_ref:
        PANEL[uid] = msg_ref
    else:
        s = await send(uid, "⏳")
        if not s:
            return
        PANEL[uid] = (s.chat.id, s.message_id)
    ASTATE[uid] = dict(kind="wiz", etype=etype, eid=None, i=0, cfg={}, single=None, qstage=None, chat=chat_id)
    await wiz_show(uid)


async def wiz_show(aid):
    st = ASTATE[aid]
    st.setdefault("steps", STEPS[st["etype"]])
    if st.get("qstage"):
        return await qwiz_show(aid)
    step = st["steps"][st["i"]]
    total = len(st["steps"])
    head = f"📝 <b>{GAME_NAME[st['etype']]}</b> — шаг {st['i'] + 1}/{total}"
    rows = []
    if step["t"] == "int":
        rows.append([btn(f"По умолчанию: {step['d']}", "a:wz:def")])
    elif step["t"] == "opt":
        rows.append([btn("Пропустить", "a:wz:skip")])
    rows.append([btn("Отмена", "a:wz:cancel", "back")])
    note = st.pop("err", None)
    t = f"{head}\n\n{step['p']}" + (f"\n\n⚠️ {note}" if note else "")
    await edit_panel(aid, t, kb(*rows))


async def wiz_set(aid, v):
    st = ASTATE[aid]
    step = st["steps"][st["i"]]
    st["cfg"][step["k"]] = v
    if st.get("single"):
        return await wiz_finish(aid)
    st["i"] += 1
    if st["i"] >= len(st["steps"]):
        if st["etype"] == "quiz":
            st["qstage"] = "q"
            st["cfg"]["questions"] = []
            return await qwiz_show(aid)
        return await wiz_finish(aid)
    await wiz_show(aid)


async def wiz_finish(aid):
    st = ASTATE[aid]
    c = st["cfg"]
    if st["etype"] == "quiz" and not c.get("questions"):
        st["qstage"] = "q"
        st["err"] = "Нужен хотя бы один вопрос."
        return await qwiz_show(aid)
    c.setdefault("cond", "")
    if st["eid"]:
        q("UPDATE events SET cfg=? WHERE id=?", json.dumps(c, ensure_ascii=False), st["eid"])
        eid = st["eid"]
    else:
        chat_id = st.get("chat") or 0
        eid = q("INSERT INTO events(type,status,cfg,created,chat_id,private) VALUES(?,?,?,?,?,?)",
                st["etype"], "draft", json.dumps(c, ensure_ascii=False), time.time(),
                chat_id, 1 if chat_id else 0).lastrowid
    ASTATE.pop(aid, None)
    if one("SELECT private FROM events WHERE id=?", eid)["private"] and aid not in ADMINS:
        t, mk = ev_card(eid)
        await edit_panel(aid, f"{ce('check')} Игра сохранена.\n\n{t}\n\nОпубликуйте её в чате, там же будет старт.",
                         kb([btn("📣 Опубликовать в чате", f"pp:{eid}")], back_row("m:main")))
    else:
        await show_event(aid, eid)


MAX_Q = 20
AI_PROMPT = (
    "Составь викторину на тему: [ТЕМА]. Количество вопросов: [N] (не больше 20). "
    "У каждого вопроса от 2 до 10 вариантов ответа и ровно один верный. Верный вариант ставь в случайное место, "
    "не всегда первым. Вопрос — до 300 символов, вариант — до 80. "
    "Выведи ТОЛЬКО список в точном формате ниже, без вступления, пояснений, markdown и нумерации вопросов. "
    "Блоки разделяй пустой строкой.\n\n"
    "Вопрос: текст вопроса\n- вариант 1\n- вариант 2\n- вариант 3\nПравильный: номер верного варианта (число)")


def parse_quiz(txt, room):
    out = []
    for i, block in enumerate([b for b in re.split(r"\n\s*\n", txt.strip()) if b.strip()], 1):
        qt, ans, c = None, [], None
        for line in block.split(NL):
            ln = line.strip()
            low = ln.lower()
            if low.startswith("вопрос:"):
                qt = ln[7:].strip()
            elif ln.startswith(("-", "•", "—")):
                ans.append(ln[1:].strip())
            elif low.startswith("правильный:"):
                d = "".join(ch for ch in ln[11:] if ch.isdigit())
                c = int(d) if d else None
        if not qt or len(qt) > 300:
            return None, f"Блок {i}: нет вопроса или он длиннее 300 символов."
        if not (2 <= len(ans) <= 10) or any(not a or len(a) > 80 for a in ans):
            return None, f"Блок {i}: нужно от 2 до 10 вариантов (каждый до 80 символов)."
        if c is None or not (1 <= c <= len(ans)):
            return None, f"Блок {i}: неверно указан номер правильного ответа."
        out.append({"q": qt, "a": ans, "c": c - 1})
    if not out:
        return None, "Не нашла ни одного вопроса."
    return out[:room], None


async def qwiz_show(aid):
    st = ASTATE[aid]
    qs = st["cfg"].setdefault("questions", [])
    stage = st["qstage"]
    cancel = [btn("Отмена", "a:wz:cancel", "back")]
    err = st.pop("err", None)
    es = f"\n\n⚠️ {err}" if err else ""
    n = len(qs) + 1
    if stage == "q":
        hint = ""
        if not qs or st.get("showprompt"):
            hint = (f"\n\n🤖 <b>Промпт для ИИ</b>. Подставьте тему и число вопросов, "
                    f"ответ ИИ целиком отправьте мне:\n<code>{h(AI_PROMPT)}</code>")
        await edit_panel(aid, f"❓ <b>Вопрос {n}</b> (всего до {MAX_Q})\n\nОтправьте текст одного вопроса (до 300 символов) "
                              f"<b>или сразу список вопросов</b> в формате ниже.{hint}{es}",
                         kb([btn("📥 Импорт вопросов от ИИ", "a:wz:imp")], [btn("🤖 Промпт для ИИ", "a:wz:prompt")], cancel))
    elif stage == "imp":
        await edit_panel(aid, f"📥 <b>Импорт вопросов от ИИ</b> (сейчас: {len(qs)}, ещё можно: {MAX_Q - len(qs)})\n\n"
                              f"Ответ ИИ отправьте мне <b>текстом</b> или файлом <b>.txt</b>.\n\n"
                              f"<code>{h(AI_PROMPT)}</code>{es}",
                         kb([btn("К ручному вводу", "a:wz:q")], cancel))
    elif stage == "a":
        await edit_panel(aid, f"❓ <b>Вопрос {n}</b>\n\nОтправьте варианты ответов — каждый с новой строки (от 2 до 10).{es}", kb(cancel))
    elif stage == "c":
        k = len(st["tmp"]["a"])
        nums = [btn(str(j), f"a:wz:c:{j}") for j in range(1, k + 1)]
        rows = [nums[i:i + 5] for i in range(0, len(nums), 5)]
        await edit_panel(aid, f"❓ <b>Вопрос {n}</b>\n\nКакой вариант правильный? Нажмите номер.{es}", kb(*rows, cancel))
    elif stage == "more":
        row = [btn("✅ Готово", "a:wz:done")]
        if len(qs) < MAX_Q:
            row.insert(0, btn("➕ Ещё вопрос", "a:wz:more"))
        await edit_panel(aid, f"✅ Добавлено. Всего вопросов: {len(qs)} из {MAX_Q}.",
                         kb(row, [btn("📥 Импорт от ИИ", "a:wz:imp")], cancel))


async def wiz_cb(aid, p):
    st = ASTATE.get(aid)
    if not st or st.get("kind") != "wiz":
        return
    op = p[2]
    if op == "cancel":
        ASTATE.pop(aid, None)
        if st.get("chat") and aid not in ADMINS:
            return await edit_panel(aid, f"{ce('info')} Настройка отменена. Нажмите /start, чтобы открыть меню.")
        return await edit_panel(aid, "Отменено.", kb(back_row("a:home")))
    if st.get("qstage"):
        if op == "c":
            j = int(p[3])
            st["tmp"]["c"] = j - 1
            st["cfg"]["questions"].append(st.pop("tmp"))
            st["qstage"] = "more"
        elif op == "imp":
            st["qstage"] = "imp"
        elif op == "q":
            st["qstage"] = "q"
        elif op == "prompt":
            st["showprompt"] = not st.get("showprompt")
        elif op == "more":
            st["qstage"] = "q"
        elif op == "done":
            st["qstage"] = None
            return await wiz_finish(aid)
        return await qwiz_show(aid)
    step = st["steps"][st["i"]]
    if op == "def":
        return await wiz_set(aid, step["d"])
    if op == "skip":
        return await wiz_set(aid, "")


async def wiz_text(aid, txt):
    st = ASTATE[aid]
    if st.get("qstage"):
        stage = st["qstage"]
        if stage in ("q", "imp") and "правильный:" in txt.lower() and "вопрос:" in txt.lower():
            room = MAX_Q - len(st["cfg"]["questions"])
            lst, err = parse_quiz(txt, room)
            if err:
                st["err"] = err
            else:
                st["cfg"]["questions"].extend(lst)
                st["qstage"] = "more"
        elif stage == "imp":
            st["err"] = "Не вижу вопросов в нужном формате (строки «Вопрос:», «- вариант», «Правильный:»)."
        elif stage == "q":
            if not txt or len(txt) > 300:
                st["err"] = "Вопрос должен быть от 1 до 300 символов."
            else:
                st["tmp"] = {"q": txt, "a": [], "c": 0}
                st["qstage"] = "a"
        elif stage == "a":
            ans = [x.strip() for x in txt.split(NL) if x.strip()]
            if not (2 <= len(ans) <= 10) or any(len(x) > 80 for x in ans):
                st["err"] = "Нужно от 2 до 10 вариантов, каждый до 80 символов."
            else:
                st["tmp"]["a"] = ans
                st["qstage"] = "c"
        elif stage == "c" and txt.isdigit() and 1 <= int(txt) <= len(st["tmp"]["a"]):
            st["tmp"]["c"] = int(txt) - 1
            st["cfg"]["questions"].append(st.pop("tmp"))
            st["qstage"] = "more"
        return await qwiz_show(aid)
    step = st["steps"][st["i"]]
    if step["t"] == "int":
        try:
            v = int(txt)
            assert step["lo"] <= v <= step["hi"]
        except Exception:
            st["err"] = f"Введите целое число от {step['lo']} до {step['hi']}."
            return await wiz_show(aid)
        return await wiz_set(aid, v)
    if not txt and step["t"] == "text":
        st["err"] = "Текст не может быть пустым."
        return await wiz_show(aid)
    await wiz_set(aid, txt[:300])


async def admin_input(m: Message):
    aid = m.from_user.id
    st = ASTATE[aid]
    k = st["kind"]
    txt = (m.text or "").strip()
    if k == "wiz" and st.get("qstage") == "imp" and m.document:
        try:
            f = await bot.get_file(m.document.file_id)
            txt = (await bot.download_file(f.file_path)).read().decode("utf-8-sig").strip()
        except Exception:
            txt = ""
    if k == "wiz":
        await safe(m.delete)
        return await wiz_text(aid, txt)
    if k == "bc":
        n = one("SELECT COUNT(*) c FROM users WHERE active=1 AND banned=0")["c"]
        ASTATE[aid] = dict(kind="bc_ok", src=(m.chat.id, m.message_id))
        await edit_panel(aid, f"📢 Отправить это сообщение {n} пользователям?",
                         kb([btn("✅ Разослать", "a:bcgo")], [btn("Отмена", "a:home", "back")]))
        return
    if k == "import":
        if not m.document:
            await safe(m.delete)
            return
        try:
            f = await bot.get_file(m.document.file_id)
            raw = (await bot.download_file(f.file_path)).read()
            n = import_db(raw)
            ASTATE.pop(aid, None)
            await edit_panel(aid, f"✅ Импорт завершён. Пользователей в файле: {n}.", kb(back_row("a:home")))
        except Exception as e:
            await edit_panel(aid, f"❌ Не удалось импортировать: {h(e)}", kb(back_row("a:home")))
        await safe(m.delete)
        return
    if k == "dm_m":
        c = await safe(bot.copy_message, st["t"], m.chat.id, m.message_id, _uid=st["t"])
        ASTATE.pop(aid, None)
        await safe(m.delete)
        await edit_panel(aid, "✅ Сообщение отправлено." if c else "❌ Не удалось отправить.", kb(back_row("a:home")))
        return
    await safe(m.delete)
    if k in ("dm_t", "us_t"):
        t = resolve(txt)
        if t is None:
            await ask(aid, k, "❌ Пользователь не найден. Отправьте @юзернейм или числовой ID.")
            return
        if k == "us_t":
            ASTATE.pop(aid, None)
            await show_card(aid, t)
        else:
            await ask(aid, "dm_m", f"✉️ Получатель: {uname(U(t))}. Отправьте сообщение (любого типа).", t=t)


# ───────────────────────────── запуск и объявления ─────────────────────────────
def conds_text(c):
    parts = []
    if c["min_level"] > 1:
        parts.append(f"уровень не ниже {c['min_level']}")
    if c["max_players"]:
        parts.append(f"максимум участников — {c['max_players']}")
    if c.get("cond"):
        parts.append(h(c["cond"]))
    return "; ".join(parts) if parts else "без ограничений"


def ann_text(eid):
    ev = one("SELECT * FROM events WHERE id=?", eid)
    c = json.loads(ev["cfg"])
    cnt = one("SELECT COUNT(*) c FROM ev_players WHERE event_id=?", eid)["c"]
    tail = f"Уже участников: {ce('user')} {cnt}"
    where = "в этом чате" if ev["private"] else ""
    if ev["type"] == "battle":
        return (f"{ce('sword')} <b>Созыв на Великую бойню{' ' + where if where else ''}!</b>\n\n"
                f"Чтобы принять участие, нажмите кнопку. Участвовать можно только с игровым ником.\n\n"
                f"{ce('info')} Условия: {conds_text(c)}\n\n{tail}")
    if ev["type"] == "quiz":
        return (f"{ce('quiz')} <b>Созыв на викторину{' ' + where if where else ''}!</b>\n\n"
                f"Чтобы принять участие, нажмите кнопку. Нужен игровой ник.\n\n"
                f"{ce('info')} Условия: {conds_text(c)}\n\n{tail}")
    return (f"{ce('game')} <b>Созыв на «Бесконечные двери»{' ' + where if where else ''}!</b>\n\n"
            f"Чтобы принять участие, нажмите кнопку. Нужен игровой ник.\n\n"
            f"{ce('info')} Условия: {conds_text(c)}\n\n{tail}")


def join_kb(eid):
    return kb([btn("Участвовать", f"ev:j:{eid}", "up", "success")])


def group_kb(eid):
    return kb([btn("Участвовать", f"ev:j:{eid}", "up", "success")],
              [btn("▶️ Начать сейчас", f"ev:go:{eid}", None, "primary")])


def busy_check(private, chat_id, eid=None):
    """Нельзя запускать вторую публичную игру и вторую игру в одном чате."""
    if not private:
        if one("SELECT 1 FROM events WHERE status IN ('registration','running') AND private=0 AND id!=?", eid or 0):
            return "Уже идёт публичное событие — сначала завершите его."
    else:
        if one("SELECT 1 FROM events WHERE status IN ('registration','running') AND private=1 AND chat_id=? AND id!=?",
               chat_id, eid or 0):
            return "В этом чате уже идёт другая игра."
    return None


async def launch_event(eid):
    ev = one("SELECT * FROM events WHERE id=?", eid)
    if not ev or ev["status"] != "draft":
        return "Игра уже запущена или не найдена."
    err = busy_check(bool(ev["private"]), ev["chat_id"], eid)
    if err:
        return err
    c = json.loads(ev["cfg"])
    c["start_at"] = time.time() + c["wait_min"] * 60 if c.get("wait_min") else None
    q("UPDATE events SET status='registration', cfg=? WHERE id=?", json.dumps(c, ensure_ascii=False), eid)
    q("DELETE FROM ev_players WHERE event_id=?", eid)
    if ev["private"]:
        await announce_private(eid)
    else:
        q("DELETE FROM ev_msgs WHERE event_id=?", eid)
        ANN_COUNT[eid] = 0
        asyncio.create_task(announce_public(eid))
    return None


async def announce_private(eid):
    ev = one("SELECT * FROM events WHERE id=?", eid)
    c = json.loads(ev["cfg"])
    m = await send_chat(ev["chat_id"], ann_text(eid), group_kb(eid))
    if m:
        c["amid"] = m.message_id
        q("UPDATE events SET cfg=? WHERE id=?", json.dumps(c, ensure_ascii=False), eid)


async def update_group_ann(eid):
    ev = one("SELECT * FROM events WHERE id=?", eid)
    c = json.loads(ev["cfg"])
    if not c.get("amid"):
        return
    await safe(bot.edit_message_text, text=ann_text(eid), chat_id=ev["chat_id"], message_id=c["amid"],
               reply_markup=group_kb(eid), link_preview_options=NOPREV)


async def close_group_ann(eid, note):
    ev = one("SELECT * FROM events WHERE id=?", eid)
    c = json.loads(ev["cfg"])
    if not c.get("amid"):
        return
    await safe(bot.edit_message_text, text=ann_text(eid) + f"\n\n{note}", chat_id=ev["chat_id"],
               message_id=c["amid"], reply_markup=None, link_preview_options=NOPREV)


async def announce_public(eid, only_new=False):
    if only_new:
        ids = [x["id"] for x in allr("SELECT id FROM users WHERE active=1 AND banned=0 AND id NOT IN "
                                     "(SELECT user_id FROM ev_players WHERE event_id=?)", eid)]
    else:
        ids = [x["id"] for x in allr("SELECT id FROM users WHERE active=1 AND banned=0")]
    text = ann_text(eid)
    for i in range(0, len(ids), 30):
        res = await asyncio.gather(*[send(u, text, join_kb(eid)) for u in ids[i:i + 30]], return_exceptions=True)
        for u, mm in zip(ids[i:i + 30], res):
            if mm and not isinstance(mm, Exception):
                q("INSERT INTO ev_msgs VALUES(?,?,?)", eid, u, mm.message_id)


async def update_ann(eid):
    text = ann_text(eid)
    rows = allr("SELECT user_id,msg_id FROM ev_msgs WHERE event_id=?", eid)
    for i in range(0, len(rows), 30):
        await asyncio.gather(*[safe(bot.edit_message_text, text=text, chat_id=x["user_id"], message_id=x["msg_id"],
                                    reply_markup=join_kb(eid), link_preview_options=NOPREV, _uid=x["user_id"])
                               for x in rows[i:i + 30]], return_exceptions=True)


async def close_ann(eid, note):
    ev = one("SELECT * FROM events WHERE id=?", eid)
    if not ev:
        return
    if ev["private"]:
        return await close_group_ann(eid, note)
    text = ann_text(eid) + f"\n\n{note}"
    rows = allr("SELECT user_id,msg_id FROM ev_msgs WHERE event_id=?", eid)
    for i in range(0, len(rows), 30):
        await asyncio.gather(*[safe(bot.edit_message_text, text=text, chat_id=x["user_id"], message_id=x["msg_id"],
                                    link_preview_options=NOPREV, _uid=x["user_id"])
                               for x in rows[i:i + 30]], return_exceptions=True)


@r.callback_query(F.data.startswith("ev:j:"))
async def ev_join(cb: CallbackQuery):
    eid, uid = int(cb.data.split(":")[2]), cb.from_user.id
    touch(cb.from_user)
    ev = one("SELECT * FROM events WHERE id=?", eid)
    if not ev or ev["status"] != "registration":
        return await cb.answer("Регистрация уже закрыта", show_alert=True)
    c = json.loads(ev["cfg"])
    row = U(uid)
    if row["banned"]:
        return await cb.answer("Вы заблокированы в боте", show_alert=True)
    if level_of(row["gwins"]) < c["min_level"]:
        return await cb.answer(f"Нужен уровень не ниже {c['min_level']}", show_alert=True)
    if not row["nick"]:
        return await cb.answer("Нужен игровой ник: откройте личку бота → Главное меню → Игровой ник", show_alert=True)
    if one("SELECT 1 FROM ev_players WHERE event_id=? AND user_id=?", eid, uid):
        return await cb.answer("Вы уже участвуете ✅", show_alert=True)
    other = player_game(uid)
    if other:
        return await cb.answer("Вы уже участвуете в другой игре", show_alert=True)
    cnt = one("SELECT COUNT(*) c FROM ev_players WHERE event_id=?", eid)["c"]
    if c["max_players"] and cnt >= c["max_players"]:
        return await cb.answer("Все места заняты", show_alert=True)
    if ev["private"]:
        ok = await send(uid, f"{ce('check')} Вы записаны в игру «{h(c['title'])}». Ждите старта в чате.")
        if not ok:
            return await cb.answer("Сначала откройте личку бота и нажмите /start", show_alert=True)
    q("INSERT INTO ev_players(event_id,user_id) VALUES(?,?)", eid, uid)
    await cb.answer("✅ Вы участвуете!", show_alert=True)
    if ev["private"]:
        await update_group_ann(eid)
    else:
        asyncio.create_task(update_ann(eid))
    if c["max_players"] and cnt + 1 >= c["max_players"]:
        asyncio.create_task(delayed_start(eid))


async def delayed_start(eid):
    await asyncio.sleep(2)
    await start_event(eid)


@r.callback_query(F.data.startswith("ev:go:"))
async def ev_go(cb: CallbackQuery):
    eid = int(cb.data.split(":")[2])
    ev = one("SELECT * FROM events WHERE id=?", eid)
    if not ev or not ev["private"] or ev["status"] != "registration":
        return await cb.answer("Игра уже не в регистрации", show_alert=True)
    if not await is_chat_admin(ev["chat_id"], cb.from_user.id):
        return await cb.answer("Начать может администратор чата", show_alert=True)
    await cb.answer()
    res = await start_event(eid, manual=True)
    if res:
        await send_chat(ev["chat_id"], f"{ce('info')} {res}")


async def start_event(eid, auto=False, manual=False):
    ev = one("SELECT * FROM events WHERE id=?", eid)
    if not ev or ev["status"] != "registration":
        return "Регистрация уже закрыта."
    if busy_check(bool(ev["private"]), ev["chat_id"], eid):
        return "Сейчас уже идёт другая игра."
    c = json.loads(ev["cfg"])
    ids = [x["user_id"] for x in allr("SELECT user_id FROM ev_players WHERE event_id=?", eid)]
    need = 1 if ev["type"] == "quiz" else 2
    if len(ids) < need:
        if auto:  # время вышло, а людей мало — переносим, а не отменяем
            wait = max(5, int(c.get("wait_min") or 5))
            c["start_at"] = time.time() + wait * 60
            q("UPDATE events SET cfg=? WHERE id=?", json.dumps(c, ensure_ascii=False), eid)
            msg = f"ℹ️ Участников меньше {need}, старт перенесён на {fmt_dur(wait * 60)}."
            if ev["private"]:
                await send_chat(ev["chat_id"], msg)
            else:
                await notify_admins(f"ℹ️ Событие #{eid}: {msg}")
            return None
        return f"Нужно минимум {need} участн."
    q("UPDATE events SET status='running' WHERE id=?", eid)
    players = {}
    for u in ids:
        row = U(u)
        players[u] = newp(row["nick"] or "Игрок", uname(row))
    g = dict(type=ev["type"], eid=eid, cfg=c, players=players, used=set(), chat=ev["chat_id"],
             private=bool(ev["private"]), task=None, phase="", logs={}, winner=None, turn=0)
    GAMES[eid] = g
    asyncio.create_task(close_ann(eid, f"{ce('info')} Регистрация закрыта."))
    coro = {"battle": run_battle, "quiz": run_quiz, "doors": run_doors}[ev["type"]](g)
    g["task"] = asyncio.create_task(run_wrapper(coro, eid))
    return None


async def run_wrapper(coro, eid):
    try:
        await coro
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("Игра упала")
        await notify_admins(f"❌ Игра #{eid} аварийно остановлена (см. логи).")
        q("UPDATE events SET status='aborted' WHERE id=?", eid)
    finally:
        GAMES.pop(eid, None)


async def stop_event(eid):
    ev = one("SELECT * FROM events WHERE id=?", eid)
    if not ev:
        return
    ids = [x["user_id"] for x in allr("SELECT user_id FROM ev_players WHERE event_id=?", eid)]
    if ev["status"] == "registration":
        q("UPDATE events SET status='cancelled' WHERE id=?", eid)
        asyncio.create_task(close_ann(eid, f"{ce('info')} Игра отменена."))
    elif ev["status"] == "running":
        g = GAMES.get(eid)
        if g and g["task"]:
            g["task"].cancel()
        GAMES.pop(eid, None)
        q("UPDATE events SET status='cancelled' WHERE id=?", eid)
        for u in ids:
            await send(u, f"{ce('info')} Игра остановлена администрацией. Нажмите /start")


async def bcast(g, text, markup=None):
    await asyncio.gather(*[send(u, text, markup) for u in g["players"] if g["players"][u]["alive"]],
                         return_exceptions=True)


async def publish_result(g, text):
    """Итоги публикуются в чат, где играли (приватные) или админам (публичные)."""
    if g["private"] and g["chat"]:
        await send_chat(g["chat"], text)
    else:
        await notify_admins(text)


def add_win(uid, gtype, public):
    q("UPDATE users SET gwins=gwins+1 WHERE id=?", uid)
    if public:
        col = WIN_COL[gtype]
        q(f"UPDATE users SET {col}={col}+1 WHERE id=?", uid)


async def confirm_winner(g, w):
    """Победитель подтверждает, что он онлайн (только публичные игры)."""
    eid = g["eid"]
    if g["private"]:
        return
    m = await send(w, f"{ce('win')} Ты выжил! Нажми кнопку, чтобы подтвердить, что ты онлайн. "
                      f"Она действует 10 минут.",
                   kb([btn("Подтвердить", f"ev:ok:{eid}", "check", "success")]))
    WIN[w] = (eid, time.time() + 600)
    if m:
        asyncio.create_task(expire_confirm(w, m.message_id))


async def expire_confirm(uid, mid):
    await asyncio.sleep(600)
    await safe(bot.edit_message_reply_markup, chat_id=uid, message_id=mid, reply_markup=None)
    WIN.pop(uid, None)


@r.callback_query(F.data.startswith("ev:ok:"))
async def ev_ok(cb: CallbackQuery):
    uid = cb.from_user.id
    w = WIN.get(uid)
    if not w or time.time() > w[1]:
        await cb.answer("Время подтверждения истекло", show_alert=True)
        await safe(cb.message.edit_reply_markup, reply_markup=None)
        return
    q("UPDATE ev_players SET confirmed=1 WHERE event_id=? AND user_id=?", w[0], uid)
    WIN.pop(uid, None)
    await cb.answer("✅ Подтверждено!", show_alert=True)
    await safe(cb.message.edit_reply_markup, reply_markup=None)
    await notify_admins(f"{ce('check')} Победитель {ulink(uid)} подтвердил, что онлайн (событие #{w[0]}).")


# ───────────────────────────── Великая бойня ─────────────────────────────
BUFFS = {
    "revival": ("b_rev", "Возрождение", "если вас убьют, вы сразу возродитесь", 10),
    "bomb": ("b_bomb", "Бомба", "если вас убьют, вы убьёте того, кто вас убил", 20),
    "blessing": ("b_bless", "Благословение", "в следующем бою вы точно выживете", 10),
    "armor": ("b_armor", "Броня", "+10% к шансу победы, если вы остались 1 на 1 с противником", 15),
}


def roll_buffs(p, mult=1):
    got = []
    for k, (_, _, _, ch) in BUFFS.items():
        if k in p["met"]:
            continue
        if random.random() * 100 < ch * mult:
            p["met"].add(k)
            p["buffs"].add(k)
            got.append(k)
    return got


def buff_lines(keys):
    return NL.join(f"{ce(BUFFS[k][0])} <b>Бафф: {BUFFS[k][1]}</b> — {BUFFS[k][2]}" for k in keys)


async def run_battle(g):
    P = g["players"]
    c = g["cfg"]
    iv = max(20, int(c["interval"]))
    intro = (f"{ce('sword')} <b>Великая бойня началась!</b>\n\nУчастников: {ce('user')} {len(P)}\n\n"
             f"Раунд проходит раз в {iv} сек. Выйти можно кнопкой ниже.")
    await asyncio.gather(*[send(u, intro, exit_kb("bt")) for u in P], return_exceptions=True)
    await asyncio.sleep(5)
    while True:
        if len(alive_ids(g)) <= 1:
            break
        await battle_round(g)
        if len(alive_ids(g)) <= 1:
            break
        await asyncio.sleep(iv)
    await finish_battle(g)


async def battle_round(st):
    P, used = st["players"], st["used"]
    nm = lambda u: h(P[u]["name"])

    def kill(u):
        p = P[u]
        p["alive"] = False
        p["buffs"] = set()
        p["met"] = set()

    pool = [u for u, p in P.items() if not p["alive"] and not p["wiz"] and not p["left"]]
    if pool and random.random() < 0.10:
        u = random.choice(pool)
        P[u]["alive"] = True
        P[u]["wiz"] = True
        await send(u, f"{ce('clover')} Похоже волшебник Кхгар возродил вас! Вы в игре", exit_kb("bt"))
    alive = alive_ids(st)
    n = len(alive)
    evt = None
    r_ = random.random() * 100
    cum = 0
    for name, ch in (("night", 20), ("double", 10), ("boss", 5), ("allbuff", 1), ("exec", 1)):
        cum += ch
        if r_ < cum:
            evt = name
            break
    if (evt in used) or (evt == "boss" and n < 4) or (evt == "exec" and n < 3) or (evt == "double" and n < 2):
        evt = None
    if evt:
        used.add(evt)
    died, per, extra, head = {}, {}, {}, None
    if evt == "night":
        head = f"{ce('night')} Похоже наступила ночь. Никто вас не видит, вы тоже..."
    elif evt == "double":
        head = f"{ce('double')} <b>Мирная ночь 2×!</b> Если ты получил бафф — значит она помогла."
        for u in alive:
            got = roll_buffs(P[u], 2)
            if got:
                extra[u] = buff_lines(got)
    elif evt == "allbuff":
        head = f"{ce('allbuff')} Мирная ночь. Похоже каждый получил бафф, не так ли?"
        for u in alive:
            opts = [b for b in BUFFS if b not in P[u]["met"]]
            if opts:
                b = random.choice(opts)
                P[u]["met"].add(b)
                P[u]["buffs"].add(b)
                extra[u] = buff_lines([b])
    elif evt == "boss":
        k = min(8, n)
        k -= k % 2
        grp = random.sample(alive, k)
        t1, t2 = grp[:k // 2], grp[k // 2:]
        surv = []
        for team in (t1, t2):
            bl = [u for u in team if "blessing" in P[u]["buffs"]]
            if bl:
                s_ = random.choice(bl)
                P[s_]["buffs"].discard("blessing")
                extra[s_] = f"{ce('b_bless')} Благословение спасло вас этой ночью"
            else:
                s_ = random.choice(team)
            surv.append(s_)
        dead = [u for u in grp if u not in surv]
        for u in dead:
            kill(u)
            died[u] = f"{ce('grave')} Похоже вас убил Грагх. Вы выбыли из игры"
        head = (f"{ce('boss')} <b>Настала ночь Грагха!</b> Бойня {k // 2}×{k // 2}.\n"
                f"Погибли: {', '.join(nm(u) for u in dead)}\nВыжили: {', '.join(nm(u) for u in surv)}")
    elif evt == "exec":
        victims = []
        for u in random.sample(alive, n // 2):
            if "blessing" in P[u]["buffs"]:
                P[u]["buffs"].discard("blessing")
                extra[u] = f"{ce('b_bless')} Благословение спасло вас этой ночью"
            else:
                victims.append(u)
        for u in victims:
            kill(u)
            died[u] = f"{ce('grave')} Ночь ужасов забрала вас. Вы выбыли из игры"
        head = (f"{ce('exec')} <b>Ночь ужасов и кошмаров.</b> Половина участников умирает.\n"
                f"Умерли: {', '.join(nm(u) for u in victims) or 'никто'}")
    else:  # дуэль
        a, b = random.sample(alive, 2)
        pa, pb = P[a], P[b]
        got = {a: roll_buffs(pa), b: roll_buffs(pb)}
        ba = "blessing" in pa["buffs"] and "blessing" not in got[a]
        bb = "blessing" in pb["buffs"] and "blessing" not in got[b]
        if ba and not bb:
            win = a
        elif bb and not ba:
            win = b
        else:
            pw = 0.5
            if n == 2:
                aa, ab = "armor" in pa["buffs"], "armor" in pb["buffs"]
                if aa and not ab:
                    pw = 0.6
                elif ab and not aa:
                    pw = 0.4
            win = a if random.random() < pw else b
        if ba:
            pa["buffs"].discard("blessing")
        if bb:
            pb["buffs"].discard("blessing")
        lose = b if win == a else a
        revived = bomb = False
        if "revival" in P[lose]["buffs"]:
            P[lose]["buffs"].discard("revival")
            revived = True
        else:
            had_bomb = "bomb" in P[lose]["buffs"]
            kill(lose)
            died[lose] = f"{ce('grave')} Похоже вас убил {nm(win)}. Вы выбыли из игры"
            if had_bomb and n > 2:
                bomb = True
                kill(win)
                died[win] = f"{ce('grave')} Похоже вас убил {nm(lose)}. Вы выбыли из игры"
        if revived:
            line = f"{ce('gun')} {nm(win)} ударил {nm(lose)}, но {nm(lose)} возродился {ce('b_rev')}"
        else:
            line = f"{ce('gun')} {nm(win)} убил {nm(lose)}"
            if bomb:
                line += f"\n{ce('b_bomb')} {nm(lose)} взорвал бомбу и забрал {nm(win)} с собой"
        cnt = len(alive_ids(st))
        head = f"{ce('circle')} <b>Вы выжили!</b>\n\n{line}\n\nОсталось игроков: {ce('user')} {cnt}"
        if win in alive_ids(st) and not revived:
            per[win] = (f"{ce('circle')} <b>Вы выжили!</b>\n\n{ce('kill')} Похоже ты убил {nm(lose)}! Так держать!"
                        f"\n\nОсталось игроков: {ce('user')} {cnt}")
        for u in (a, b):
            if got[u] and P[u]["alive"]:
                extra[u] = buff_lines(got[u])
    jobs = []
    for u in alive_ids(st):
        t = per.get(u) or head
        if extra.get(u):
            t += NL * 2 + extra[u]
        jobs.append(send(u, t, exit_kb("bt")))
    for u, t in died.items():
        jobs.append(send(u, t))
    await asyncio.gather(*jobs, return_exceptions=True)


async def finish_battle(g):
    P, eid = g["players"], g["eid"]
    alive = alive_ids(g)
    q("UPDATE events SET status='finished' WHERE id=?", eid)
    if not alive:
        await publish_result(g, f"{ce('sword')} Великая бойня #{eid} завершилась без победителя.")
        return
    w = alive[0]
    add_win(w, "battle", not g["private"])
    wname = h(P[w]["name"])
    done = f"{ce('sword')} <b>Великая бойня завершена!</b>\n\nПобедитель: {wname}"
    await asyncio.gather(*[send(u, done) for u in P if u != w], return_exceptions=True)
    await confirm_winner(g, w)
    await publish_result(g, f"{ce('sword')} <b>Великая бойня завершена!</b>\n\nПобедитель: {wname}")


@r.callback_query(F.data == "bt:exit")
async def bt_exit(cb: CallbackQuery):
    uid = cb.from_user.id
    g = player_game(uid)
    if g and g["type"] == "battle":
        p = g["players"][uid]
        p["alive"] = False
        p["left"] = True
        p["buffs"] = set()
        await cb.answer("Вы вышли из бойни")
        await safe(cb.message.edit_text, f"{ce('sword')} Вы вышли из Великой бойни. Нажмите /start, чтобы открыть меню.",
                   reply_markup=None)
    else:
        await cb.answer("Вы не участвуете в бойне", show_alert=True)


# ───────────────────────────── Бесконечные двери ─────────────────────────────
DOOR_POOL = [("rat", 3), ("gas", 2), ("dark", 3), ("khark", 1), ("poison", 1), ("pancake", 1),
             ("dbomb", 2), ("flower", 3), ("gift", 2), ("moon", 1), ("peacock", 2), ("seer", 2),
             ("gnome", 2), ("scroll", 1), ("vision", 2), ("titan", 1), ("dice", 3), ("demon", 3),
             ("death", 2), ("potion", 3), ("dmg2", 1), ("mines", 3), ("shield", 1), ("revenge", 1),
             ("armor_d", 1)]
GOLD_POOL = ["apple", "balm", "butterfly"]
ROOM_SHARED = {"rat", "dbomb"}  # эти события задевают всю комнату


def roll_result(p, dtype):
    """Что за дверью. Золотая дверь открывается только с ключом (ключ тратится)."""
    if dtype == "gold":
        if p["key"]:
            p["key"] = False
            return "g_" + random.choice(GOLD_POOL)
        return None
    x = random.random() * 100
    if x < 0.01:
        return "instant"
    if x < 0.02:
        return "victory"
    if x < 50:  # 50% — что-то произошло, 50% — пусто
        keys, w = zip(*DOOR_POOL)
        return random.choices(keys, w)[0]
    return "empty"


def roll_doors(p):
    pg = 30 if p["dark"] else min(60, 10 + p["gold_bonus"])
    p["dark"] = False
    doors = ["gold" if random.random() * 100 < pg else "normal" for _ in range(p["doors_n"])]
    p["danger"] = None
    if p["vision"]:
        p["vision"] = False
        for i, d in enumerate(doors):
            if d == "gold" and not p["key"]:
                p["danger"] = i
                break
    return doors


def make_rooms(alive):
    """10% шанс, что игрок попадёт в комнату к другому игроку."""
    rooms = {u: [u] for u in alive}
    paired = set()
    order = list(alive)
    random.shuffle(order)
    for u in order:
        if u in paired or random.random() >= 0.10:
            continue
        others = [x for x in alive if x != u and x not in paired]
        if not others:
            continue
        x = random.choice(others)
        paired.update((u, x))
        rooms[u] = [u, x]
        rooms[x] = [u, x]
    return rooms


def hurt(g, u, n):
    p = g["players"][u]
    if not p["alive"] or n <= 0 or p["shield"] > 0:
        return
    dmg = n * (2 if p["dmg2"] else 1)
    if p["armor"]:
        dmg = max(0, dmg - 1)
    p["hp"] -= dmg
    if p["hp"] <= 0:
        kill_player(g, u)


def heal(g, u, n, cap=True):
    p = g["players"][u]
    if not p["alive"]:
        return
    p["hp"] = min(p["maxhp"], p["hp"] + n) if cap else p["hp"] + n


def kill_player(g, u):
    p = g["players"][u]
    p["alive"] = False
    p["hp"] = 0
    log_add(g, u, f"{ce('grave')} Вы выбыли из игры")


def log_add(g, u, text):
    g["logs"].setdefault(u, []).append(text)


def hearts(p):
    return f"{ce('heart')} {max(0, p['hp'])}/{p['maxhp']}"


def turn_text(p, n, left):
    return (f"{ce('door')} <b>Ход #{n}</b>\n\n"
            f"Выбери одну дверь снизу. Если ты не выберешь — потеряешь сердце.\n\n"
            f"{ce('turn')} Осталось: <b>{fmt_t(left)}</b>\n"
            f"Сердца: {hearts(p)}")


def door_kb(eid, p):
    row = []
    for i, d in enumerate(p["doors"]):
        icon = "gdoor" if d == "gold" else "door"
        label = "🔴" if p.get("danger") == i else "\u2800"
        row.append(btn(label, f"dr:{eid}:{i}", icon))
    return kb(row)


async def run_doors(g):
    P, c, eid = g["players"], g["cfg"], g["eid"]
    T = max(5, min(25, int(c.get("round") or 15)))
    intro = (f"{ce('game')} <b>Бесконечные двери начались!</b>\n\n"
             f"Игроков: {ce('user')} {len(P)}. По умолчанию у каждого {ce('heart')} 3 сердца. "
             f"Выбирайте двери вовремя.")
    await bcast(g, intro)
    await asyncio.sleep(4)
    n = 0
    while True:
        alive = alive_ids(g)
        if len(alive) <= 1:
            break
        n += 1
        g["turn"] = n
        g["logs"] = {}
        g["phase"] = "choose"
        for u in alive:
            P[u]["pick"] = None
            P[u]["doors"] = roll_doors(P[u])
            P[u]["mg"] = None
        await asyncio.gather(*[door_send(g, u, n, T) for u in alive], return_exceptions=True)
        deadline = time.time() + T
        while time.time() < deadline:
            pending = [u for u in alive if P[u]["alive"] and P[u]["pick"] is None]
            if not pending:
                break
            await asyncio.sleep(min(3, max(0.1, deadline - time.time())))
            await asyncio.gather(*[door_tick(g, u, n) for u in pending], return_exceptions=True)
        g["phase"] = "resolve"
        rooms = make_rooms(alive)
        picked_items = {}
        evk = {}
        for u in alive:
            p = P[u]
            if not p["alive"]:
                continue
            if p["pick"] is None:
                log_add(g, u, f"{ce('heart')} Вы не выбрали дверь и потеряли сердце")
                hurt(g, u, 1)
                await edit_p(u, p["door_mid"], f"{ce('cross')} Вы не успели выбрать дверь.", None)
                continue
            p["doors_used"] = True
            key = roll_result(p, p["doors"][p["pick"]])
            await edit_p(u, p["door_mid"], f"{ce('check')} Вы открыли дверь. Смотрите результат ниже.", None)
            if key is None:
                continue
            if key in ("g_apple", "g_balm", "g_butterfly") or key in DOOR_KEYS_ITEMS:
                picked_items[u] = key
            evk[u] = key
            apply_outcome(g, u, key, rooms, picked_items)
        for u in alive:
            p = P[u]
            if not p["alive"] and u not in g["logs"]:
                continue
            lines = g["logs"].get(u) or [f"{ce('empty')} Ничего не произошло"]
            hdr = f"{ce('heart')} Сердца: {hearts(p)}"
            text = NL.join(lines) + f"\n\n{hdr}"
            ek = evk.get(u)
            if ek and ek != "empty":  # эмодзи только у события или предмета
                await send(u, ce(ek[2:] if ek.startswith("g_") else ek))
            await send(u, text)
        # мини-игры идут в комнате
        mg_players = [u for u in alive if P[u]["alive"] and P[u]["mg"]]
        g["phase"] = "room"
        await asyncio.gather(*[mg_send(g, u) for u in mg_players], return_exceptions=True)
        await asyncio.sleep(ROOM_T)
        for u in mg_players:
            if P[u]["mg"] and not P[u]["mg"].get("done"):
                await mg_default(g, u)
        for u in alive_ids(g):
            if P[u]["shield"] > 0:
                P[u]["shield"] -= 1
        if g.get("winner"):
            break
    await finish_doors(g)


DOOR_KEYS_ITEMS = {"khark", "poison", "pancake", "flower", "gift", "gnome", "scroll", "titan", "seer",
                   "dark", "vision", "dice", "demon", "death", "potion", "dmg2", "mines", "shield",
                   "revenge", "armor_d", "rat", "gas", "dbomb", "moon", "peacock", "empty"}


async def door_send(g, u, n, T):
    p = g["players"][u]
    p["deadline"] = time.time() + T
    p["door_mid"] = None
    m = await send(u, turn_text(p, n, T), door_kb(g["eid"], p))
    if m:
        p["door_mid"] = m.message_id


async def door_tick(g, u, n):
    p = g["players"][u]
    left = p["deadline"] - time.time()
    if left <= 0 or p["pick"] is not None:
        return
    await edit_p(u, p["door_mid"], turn_text(p, n, left), door_kb(g["eid"], p))


@r.callback_query(F.data.startswith("dr:"))
async def door_cb(cb: CallbackQuery):
    parts = cb.data.split(":")
    if parts[1] == "x":
        return await door_exit(cb)
    eid, idx = int(parts[1]), int(parts[2])
    uid = cb.from_user.id
    g = GAMES.get(eid)
    if not g or g["type"] != "doors" or uid not in g["players"]:
        return await cb.answer("Игра не активна", show_alert=True)
    p = g["players"][uid]
    if not p["alive"] or p["pick"] is not None or g.get("phase") != "choose":
        return await cb.answer("Ход уже закрыт", show_alert=True)
    if idx >= len(p["doors"]):
        return await cb.answer()
    if p["doors"][idx] == "gold" and not p["key"]:
        await cb.answer("НЕТ КОЛЮЧА! ВЫБЕРИ ДРУГУЮ ДВЕРЬ ИЛИ ТЫ ПОТЕРЯЕШЬ СЕРДЦЕ", show_alert=True)
        return
    p["pick"] = idx
    await cb.answer("Дверь выбрана")
    await safe(cb.message.edit_text, f"{ce('check')} Вы выбрали дверь. Ждём остальных…", reply_markup=None)


async def door_exit(cb: CallbackQuery):
    uid = cb.from_user.id
    g = player_game(uid)
    if not g or g["type"] != "doors":
        return await cb.answer("Вы не в игре", show_alert=True)
    p = g["players"][uid]
    p["alive"] = False
    p["left"] = True
    await cb.answer("Вы вышли из игры")
    await safe(cb.message.edit_text, f"{ce('info')} Вы вышли из «Бесконечных дверей». Нажмите /start.", reply_markup=None)


@r.callback_query(F.data == "dr:x")
async def door_exit_cb(cb: CallbackQuery):
    await door_exit(cb)


def apply_outcome(g, u, key, rooms, picked_items):
    P = g["players"]
    p = P[u]
    alive = alive_ids(g)
    room = rooms.get(u, [u])
    nm = lambda x: h(P[x]["name"])

    if key.startswith("g_"):
        item = key[2:]
        if item == "apple":
            P[u]["hp"] += 2
            log_add(g, u, f"{ce('apple')} Золотое яблоко: +2 сердца (может превысить максимум)")
        elif item == "balm":
            heal(g, u, 1)
            log_add(g, u, f"{ce('balm')} Бальзам: +1 сердце")
        else:
            others = [x for x in alive if x != u]
            if others:
                x = random.choice(others)
                p["hp"], P[x]["hp"] = P[x]["hp"], p["hp"]
                log_add(g, u, f"{ce('butterfly')} Кровавая бабочка: вы поменялись здоровьем с {nm(x)}")
                log_add(g, x, f"{ce('butterfly')} Кровавая бабочка поменяла ваше здоровье")
            else:
                log_add(g, u, f"{ce('butterfly')} Кровавая бабочка улетела, никого не нашла")
        return

    if key == "empty":
        if random.random() < 0.10:
            p["key"] = True
            log_add(g, u, f"{ce('empty')} Похоже за дверью пусто… но вы нашли ключ 🔑")
        else:
            log_add(g, u, f"{ce('empty')} Похоже за дверью пусто")
    elif key == "instant":
        log_add(g, u, f"{ce('instant')} Мгновенная смерть…")
        kill_player(g, u)
    elif key == "victory":
        g["winner"] = u
        log_add(g, u, f"{ce('victory')} Это победа! Ты выйграл.")
    elif key == "rat":
        for x in (room if True else [u]):
            if x == u or x in room:
                hurt(g, x, 1)
                log_add(g, x, f"{ce('rat')} Крыса укусила вас: -1 сердце")
    elif key == "gas":
        for x in alive:
            hurt(g, x, 2)
            log_add(g, x, f"{ce('gas')} Ядовитый газ: -2 сердца")
    elif key == "dbomb":
        for x in room:
            hurt(g, x, 2)
            log_add(g, x, f"{ce('dbomb')} Комната обвалилась: -2 сердца")
    elif key == "moon":
        for x in alive:
            hurt(g, x, 1)
            log_add(g, x, f"{ce('moon')} Кровавая луна: -1 сердце")
    elif key == "peacock":
        for x in alive:
            heal(g, x, 1)
            log_add(g, x, f"{ce('peacock')} Великий павлин: +1 сердце")
    elif key == "dark":
        p["dark"] = True
        log_add(g, u, f"{ce('dark')} Темнота. Следующая дверь будет случайной")
    elif key == "khark":
        extra = 1 if random.random() < 0.5 else 0
        p["hp"] += 1 + extra
        log_add(g, u, f"{ce('khark')} Зелье Кхарга: +{1 + extra} сердца (может превысить максимум)")
    elif key == "poison":
        target = u
        others = [x for x in alive if x != u]
        if others and random.random() < 0.5:
            target = random.choice(others)
        kill_player(g, target)
        log_add(g, u, f"{ce('poison')} Яд подействовал на {nm(target)}")
        if target != u:
            log_add(g, target, f"{ce('poison')} Вас отравили ядом")
    elif key == "pancake":
        p["doors_n"] = 2
        if p["hp"] < p["maxhp"]:
            p["hp"] = p["maxhp"]
        log_add(g, u, f"{ce('pancake')} Жирные блинчики: здоровье восстановлено, теперь 2 двери за ход")
    elif key == "flower":
        heal(g, u, 1)
        log_add(g, u, f"{ce('flower')} Лечебный цветок: +1 сердце")
    elif key == "gift":
        p["gold_bonus"] = min(40, p["gold_bonus"] + 10)
        log_add(g, u, f"{ce('gift')} Дар: золотые двери встречаются чаще")
    elif key == "seer":
        cands = [x for x in alive if x != u and picked_items.get(x) and picked_items[x] != "seer"]
        if cands:
            x = random.choice(cands)
            copied = picked_items[x]
            log_add(g, u, f"{ce('seer')} Всевидящее око: вы забрали находку {nm(x)}")
            apply_outcome(g, u, copied, rooms, {})
        else:
            log_add(g, u, f"{ce('seer')} Всевидящее око: никто ничего не нашёл в этом ходу")
    elif key == "gnome":
        if random.random() < 0.5:
            heal(g, u, 1, cap=False)
            log_add(g, u, f"{ce('gnome')} Гном принял дар: бафф +1 сердце")
        else:
            hurt(g, u, 1)
            log_add(g, u, f"{ce('gnome')} Гном принял дар: дебафф -1 сердце")
    elif key == "scroll":
        dead = [x for x in P if not P[x]["alive"] and not P[x]["left"]]
        if dead:
            x = random.choice(dead)
            P[x]["alive"] = True
            P[x]["hp"] = 1
            log_add(g, u, f"{ce('scroll')} Перо и пергамент воскресили {nm(x)}")
            log_add(g, x, f"{ce('scroll')} Вас воскресили! Вы снова в игре с 1 сердцем")
        else:
            log_add(g, u, f"{ce('scroll')} Перо и пергамент: воскрешать некого")
    elif key == "vision":
        p["vision"] = True
        log_add(g, u, f"{ce('vision')} Зелье видений: опасная дверь подсветится в следующем ходу")
    elif key == "titan":
        p["maxhp"] = max(p["maxhp"], 4)
        log_add(g, u, f"{ce('titan')} Здоровье титана: максимум сердец 4")
    elif key == "dice":
        p["mg"] = {"kind": "dice"}
    elif key == "demon":
        p["mg"] = {"kind": "demon", "code": "".join(random.choice("0123456789") for _ in range(3)),
                   "buf": "", "t0": 0.0}
    elif key == "death":
        targets = random.sample(alive, min(3, len(alive)))
        p["mg"] = {"kind": "death", "targets": targets}
    elif key == "potion":
        p["mg"] = {"kind": "potion"}
    elif key == "dmg2":
        p["dmg2"] = True
        log_add(g, u, f"{ce('dmg2')} Получаемый урон ×2 до конца игры")
    elif key == "mines":
        p["mg"] = {"kind": "mines", "mine": random.randrange(9), "safe": 0, "opened": []}
    elif key == "shield":
        p["shield"] = 3
        log_add(g, u, f"{ce('shield')} Щит героев: 3 комнаты без урона")
    elif key == "revenge":
        victims = random.sample(alive, len(alive) // 2)
        for x in victims:
            kill_player(g, x)
        log_add(g, u, f"{ce('revenge')} Месть Кхарга: выбыли {len(victims)} игроков")
    elif key == "armor_d":
        p["armor"] = True
        log_add(g, u, f"{ce('armor_d')} Урон уменьшен на 1 до конца игры")


async def mg_send(g, u):
    p = g["players"][u]
    mg = p["mg"]
    mg["t0"] = time.time()
    text, markup = mg_ui(g, u)
    m = await send(u, text, markup)
    p["mg_mid"] = m.message_id if m else None


def mg_ui(g, u):
    p = g["players"][u]
    mg = p["mg"]
    eid = g["eid"]
    k = mg["kind"]
    if k == "dice":
        rows = [[btn(str(i), f"mg:{eid}:{u}:{i}") for i in range(1, 4)],
                [btn(str(i), f"mg:{eid}:{u}:{i}") for i in range(4, 7)]]
        return (f"{ce('dice')} <b>Кубик.</b> Выберите число. Если выпадет оно — +1 сердце.", kb(*rows))
    if k == "demon":
        digits = [btn(str(i), f"mg:{eid}:{u}:{i}") for i in range(10)]
        rows = [digits[:5], digits[5:]]
        return (f"{ce('demon')} <b>Бешеный демон.</b> Быстро наберите код: <code>{mg['code']}</code>\n"
                f"Быстро (до 5 сек) — +1 сердце, медленно — -1 сердце.\nВведено: {mg['buf'] or '—'}", kb(*rows))
    if k == "death":
        rows = [[btn(P_name(g, t), f"mg:{eid}:{u}:{t}", "death")] for t in mg["targets"]]
        return (f"{ce('death')} <b>Игра в смерть.</b> Выберите, кто умрёт. Если не выберете, умрёте сами.", kb(*rows))
    if k == "potion":
        return (f"{ce('potion')} <b>Странное зелье.</b> 50/50: +1 сердце или -1 сердце. "
                f"Выпейте до конца раунда.", kb([btn("Выпить", f"mg:{eid}:{u}:p", "potion")]))
    if k == "mines":
        opened = set(mg["opened"])
        rows = []
        for r_ in range(3):
            row = []
            for c_ in range(3):
                i = r_ * 3 + c_
                label = "✅" if i in opened and i != mg["mine"] else ("💥" if i in opened else "⬜")
                row.append(btn(label, f"mg:{eid}:{u}:{i}"))
            rows.append(row)
        return (f"{ce('mines')} <b>Багнутые мины.</b> Откройте 3 безопасные клетки: "
                f"+1 к максимуму сердец или +1 сердце. Одна клетка — мина (-1 сердце).", kb(*rows))
    return ("—", None)


def P_name(g, uid):
    return h(g["players"][uid]["name"])[:20]


async def mg_done(g, u, text):
    p = g["players"][u]
    p["mg"]["done"] = True
    await edit_p(u, p["mg_mid"], text, None)


async def mg_default(g, u):
    p = g["players"][u]
    mg = p["mg"]
    if mg["kind"] == "death" and p["alive"]:
        kill_player(g, u)
        await mg_done(g, u, f"{ce('death')} Вы не выбрали и умерли сами.")
    else:
        await mg_done(g, u, f"{ce('info')} Время вышло.")


@r.callback_query(F.data.startswith("mg:"))
async def mg_cb(cb: CallbackQuery):
    _, eid, tu, act = cb.data.split(":", 3)
    eid, tu, uid = int(eid), int(tu), cb.from_user.id
    g = GAMES.get(eid)
    if not g or g["type"] != "doors" or uid != tu or uid not in g["players"]:
        return await cb.answer("Это не ваша мини-игра", show_alert=True)
    p = g["players"][uid]
    mg = p["mg"]
    if not mg or mg.get("done") or not p["alive"]:
        return await cb.answer("Уже недоступно", show_alert=True)
    k = mg["kind"]
    await cb.answer()
    if k == "dice":
        roll = random.randint(1, 6)
        if int(act) == roll:
            heal(g, uid, 1)
            res = f"{ce('check')} Выпало {roll}. Вы угадали: +1 сердце"
        else:
            res = f"{ce('cross')} Выпало {roll}. Не угадали."
        return await mg_done(g, uid, f"{ce('dice')} {res}\nСердца: {hearts(p)}")
    if k == "demon":
        if not act.isdigit() or len(mg["buf"]) >= 3:
            return
        mg["buf"] += act
        if len(mg["buf"]) < 3:
            text, markup = mg_ui(g, uid)
            return await edit_p(uid, p["mg_mid"], text, markup)
        elapsed = time.time() - mg["t0"]
        if mg["buf"] == mg["code"]:
            if elapsed <= 5:
                heal(g, uid, 1)
                res = f"{ce('check')} Быстро! +1 сердце"
            else:
                hurt(g, uid, 1)
                res = f"{ce('cross')} Медленно: -1 сердце"
        else:
            hurt(g, uid, 1)
            res = f"{ce('cross')} Неверный код: -1 сердце"
        return await mg_done(g, uid, f"{ce('demon')} {res}\nСердца: {hearts(p)}")
    if k == "death":
        t = int(act)
        if t not in alive_ids(g):
            return
        kill_player(g, t)
        if t == uid:
            res = f"{ce('death')} Вы выбрали смерть себя."
        else:
            res = f"{ce('death')} Вы выбрали {P_name(g, t)}. Жизнь {P_name(g, t)} оборвалась."
            await send(t, f"{ce('death')} Вас выбрали в «Игре в смерть». Вы выбыли из игры.")
        return await mg_done(g, uid, res)
    if k == "potion":
        if random.random() < 0.5:
            heal(g, uid, 1)
            res = f"{ce('check')} Зелье вылечило: +1 сердце"
        else:
            hurt(g, uid, 1)
            res = f"{ce('cross')} Зелье навредило: -1 сердце"
        return await mg_done(g, uid, f"{ce('potion')} {res}\nСердца: {hearts(p)}")
    if k == "mines":
        i = int(act)
        if i in mg["opened"]:
            return
        mg["opened"].append(i)
        if i == mg["mine"]:
            hurt(g, uid, 1)
            return await mg_done(g, uid, f"{ce('mines')} Мина! -1 сердце.\nСердца: {hearts(p)}")
        mg["safe"] += 1
        if mg["safe"] >= 3:
            if p["hp"] < p["maxhp"]:
                heal(g, uid, 1)
                res = "+1 сердце"
            else:
                p["maxhp"] += 1
                heal(g, uid, 1)
                res = "+1 к максимуму сердец"
            return await mg_done(g, uid, f"{ce('mines')} Вы прошли мины: {res}.\nСердца: {hearts(p)}")
        text, markup = mg_ui(g, uid)
        await edit_p(uid, p["mg_mid"], text, markup)


async def finish_doors(g):
    P, eid = g["players"], g["eid"]
    alive = alive_ids(g)
    q("UPDATE events SET status='finished' WHERE id=?", eid)
    w = g.get("winner") or (alive[0] if len(alive) == 1 else None)
    if w is None:
        await publish_result(g, f"{ce('game')} «Бесконечные двери» #{eid} завершились без победителя.")
        return
    add_win(w, "doors", not g["private"])
    wname = h(P[w]["name"])
    done = f"{ce('game')} <b>Бесконечные двери завершены!</b>\n\nПобедитель: {wname}"
    await asyncio.gather(*[send(u, done) for u in P if u != w], return_exceptions=True)
    await confirm_winner(g, w)
    await publish_result(g, done)


# ───────────────────────────── Викторина ─────────────────────────────
def quiz_text(qq, qi, left=None, answered=False, result=None):
    t = (f"Вопрос {qnum(qi + 1)}\n\n<b>{h(qq['q'])}</b>\n\nВозможные ответы:\n\n"
         + NL.join(f"{ce('dash')} {h(a)}" for a in qq["a"]))
    if left is not None:
        t += f"\n\n{ce('timer')} До конца раунда осталось {fmt_t(left)} секунд."
    if answered:
        t += f"\n{ce('check')} Ответ принят"
    if result:
        t += f"\n\n{result}"
    return t


def quiz_kb(eid, qi, k):
    btns = []
    for j in range(1, k + 1):
        icon = f"q{j}" if j <= 9 else "l10"
        btns.append(btn("\u2800" if BTN_ICONS else str(j), f"qz:{eid}:{qi}:{j}", icon if BTN_ICONS else None))
    return kb(*[btns[i:i + 5] for i in range(0, len(btns), 5)])


async def run_quiz(g):
    P, c, eid = g["players"], g["cfg"], g["eid"]
    Q = c["questions"]
    T = c["qtime"]
    intro = (f"{ce('quiz')} <b>Викторина начинается!</b> Вопросов: {len(Q)}. "
             f"Чем быстрее верный ответ, тем больше очков.")
    await asyncio.gather(*[send(u, intro) for u in P], return_exceptions=True)
    await asyncio.sleep(4)
    for qi, qq in enumerate(Q):
        for p in P.values():
            p["ans"] = None
            p["pts"] = 0
            p["last"] = None
        g.update(q=qi, active=True, t0=time.time(), deadline=time.time() + T)
        markup = quiz_kb(eid, qi, len(qq["a"]))
        first = quiz_text(qq, qi, T)

        async def first_send(u):
            m = await send(u, first, markup)
            P[u]["mid"] = m.message_id if m else None
            P[u]["last"] = first
        await asyncio.gather(*[first_send(u) for u in P], return_exceptions=True)
        g["t0"] = time.time()
        g["deadline"] = g["t0"] + T

        async def tick(u):
            p = P[u]
            if not p["mid"]:
                return
            txt = quiz_text(qq, qi, max(0, g["deadline"] - time.time()), p["ans"] is not None)
            if txt != p["last"]:
                p["last"] = txt
                await safe(bot.edit_message_text, text=txt, chat_id=u, message_id=p["mid"], reply_markup=markup, _uid=u)
        while time.time() < g["deadline"] and not all(p["ans"] is not None for p in P.values()):
            t_start = time.time()
            await asyncio.gather(*[tick(u) for u in P], return_exceptions=True)
            await asyncio.sleep(max(0.05, 1 - (time.time() - t_start)))
        g["active"] = False
        right = qq["a"][qq["c"]]

        async def finish_q(u):
            p = P[u]
            if not p["mid"]:
                return
            if p["ans"] is None:
                res = f"{ce('cross')} Вы не ответили."
            elif p["ans"] - 1 == qq["c"]:
                res = f"{ce('check')} Верно! +{p['pts']} {ce('pts')}"
            else:
                res = f"{ce('cross')} Неверно."
            res += f"\nПравильный ответ: <b>{h(right)}</b>"
            await safe(bot.edit_message_text, text=quiz_text(qq, qi, None, False, res), chat_id=u,
                       message_id=p["mid"], reply_markup=None, _uid=u)
        await asyncio.gather(*[finish_q(u) for u in P], return_exceptions=True)
        await asyncio.sleep(4)
    await finish_quiz(g)


async def finish_quiz(g):
    P, eid = g["players"], g["eid"]
    q("UPDATE events SET status='finished' WHERE id=?", eid)
    rank = sorted(P.items(), key=lambda kv_: -kv_[1]["score"])
    if rank and rank[0][1]["score"] > 0:
        add_win(rank[0][0], "quiz", not g["private"])
    top = rank[:10]
    body = NL.join(f"{qnum(i + 1)} {h(p['name'])} {ce('dash')} {p['score']} {ce('pts')}" for i, (_, p) in enumerate(top))
    base = f"{ce('quiz')} <b>Викторина завершена!</b>\n\n{body}"
    jobs = []
    for pos, (u, p) in enumerate(rank, 1):
        t = base
        if pos > 10:
            t += f"\n\nВаше место: {pos} {ce('dash')} {p['score']} {ce('pts')}"
        jobs.append(send(u, t))
    await asyncio.gather(*jobs, return_exceptions=True)
    adm = NL.join(f"{i + 1}. {h(p['name'])} — {p['score']}" for i, (_, p) in enumerate(rank[:5]))
    await publish_result(g, f"{ce('quiz')} <b>Викторина #{eid} завершена.</b>\n{adm}")


@r.callback_query(F.data.startswith("qz:"))
async def quiz_answer(cb: CallbackQuery):
    _, eid, qi, ans = cb.data.split(":")
    eid, qi, ans, uid = int(eid), int(qi), int(ans), cb.from_user.id
    g = GAMES.get(eid)
    if not g or g["type"] != "quiz" or uid not in g["players"]:
        await cb.answer("Вы не участвуете в этой викторине", show_alert=True)
        return
    if g.get("q") != qi or not g.get("active") or time.time() > g["deadline"]:
        await cb.answer("Время вышло", show_alert=True)
        return
    p = g["players"][uid]
    if p["ans"] is not None:
        await cb.answer("Ответ уже принят — изменить его нельзя", show_alert=True)
        return
    qq = g["cfg"]["questions"][qi]
    T = g["cfg"]["qtime"]
    el = max(0.0, time.time() - g["t0"])
    p["ans"] = ans
    if ans - 1 == qq["c"]:
        bonus = int(round(max(100, min(500, 500 - 400 * el / T))))
        p["pts"] = 1000 + bonus
        p["score"] += p["pts"]
    await cb.answer("Ответ принят ✅")


# ───────────────────────────── планировщик ─────────────────────────────
async def scheduler():
    last_clean = 0
    while True:
        await asyncio.sleep(1)
        try:
            now = time.time()
            for ev in allr("SELECT id, cfg FROM events WHERE status='registration'"):
                c = json.loads(ev["cfg"])
                if c.get("start_at") and now >= c["start_at"]:
                    res = await start_event(ev["id"], auto=True)
                    if res:
                        log.info("Старт события %s: %s", ev["id"], res)
                elif ev["id"] not in ANN_COUNT or time.time() - ANN_COUNT.get(("t", ev["id"]), 0) > 10:
                    ANN_COUNT[("t", ev["id"])] = time.time()
                    cnt = one("SELECT COUNT(*) c FROM ev_players WHERE event_id=?", ev["id"])["c"]
                    if ANN_COUNT.get(ev["id"]) != cnt:
                        ANN_COUNT[ev["id"]] = cnt
                        if one("SELECT private FROM events WHERE id=?", ev["id"])["private"]:
                            asyncio.create_task(update_group_ann(ev["id"]))
                        else:
                            asyncio.create_task(update_ann(ev["id"]))
            if now - last_clean > 3600:
                last_clean = now
                for uid in list(MENU):
                    MENU[uid] = {k: v for k, v in MENU[uid].items() if now - v < MENU_TTL}
                    if not MENU[uid]:
                        MENU.pop(uid, None)
        except Exception:
            log.exception("scheduler")


# ───────────────────────────── общий обработчик сообщений ─────────────────────────────
@r.message(F.chat.type == "private")
async def on_message(m: Message):
    uid = m.from_user.id
    if uid in ASTATE and (uid in ADMINS or ASTATE[uid].get("kind") == "wiz"):
        return await admin_input(m)
    if uid in NICKWAIT:
        if time.time() - NICKWAIT[uid][2] > NICK_TTL or not m.text:
            NICKWAIT.pop(uid, None)
        else:
            return await nick_input(m)
    if m.text and m.text.startswith("/"):
        return


@dp.errors()
async def on_error(event):
    exc = event.exception
    if isinstance(exc, TelegramForbiddenError):
        return True
    if isinstance(exc, TelegramBadRequest) and ("not modified" in str(exc) or "query is too old" in str(exc)):
        return True
    log.error("Необработанная ошибка: %r", exc, exc_info=exc)
    return True


async def main():
    dp.include_router(r)
    global BOT_USERNAME
    me = await bot.get_me()
    BOT_USERNAME = me.username or ""
    for ev in allr("SELECT id, private, chat_id FROM events WHERE status='running'"):
        q("UPDATE events SET status='aborted' WHERE id=?", ev["id"])
        for x in allr("SELECT user_id FROM ev_players WHERE event_id=?", ev["id"]):
            await send(x["user_id"], f"{ce('info')} Игра прервана из-за перезапуска бота.")
    asyncio.create_task(scheduler())
    log.info("Бот @%s запущен", BOT_USERNAME)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
