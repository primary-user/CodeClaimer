"""
refunds.py — Unclaimed codes going back to the people who shared them.

Every path that hands a code back runs through here: the one time sweep of
codes left behind, servers that remove CodeClaimer, deleted cards, moderator
withdrawals and the 60 day cleanup. The rules:

  * One DM per sharer, never one per code. Codes wait in the queue for a
    short window so a burst (a mod deleting 30 cards) becomes one message.
  * Up to INLINE_MAX codes sit in the message itself, item line then bare
    code line, so they copy on mobile. More than that come as codes.txt.
  * Each DM says why the codes came back, grouped by reason and server.
  * If Discord won't deliver the DM (closed DMs, no server in common), the
    codes are held. The next time that person uses CodeClaimer they get one
    private note with a button to collect them. Nothing is ever lost.
  * The ledger records every code before anything is sent, so a restart
    never sends twice and never drops one. Once a code reaches its sharer it
    is blanked from the ledger, and daily backups age out after 7 days.
  * Codes go to the sharer on record (the person who posted the drop), never
    to the server owner.

The one time sweep finds codes nobody can claim:
  left       the server no longer has CodeClaimer
  no_server  an old v1 drop with no server id and no card left to claim
  missing    the card or its whole channel was deleted
  hidden     CodeClaimer can no longer see the channel, so the card is stuck
REFUND_SWEEP=dry (default) only logs what it would do. REFUND_SWEEP=live does
it once and records that it ran. REFUND_SWEEP=off skips it.

Servers that remove CodeClaimer from now on: their codes go back 7 days after
the removal, unless CodeClaimer is added back first.
"""
import asyncio
import io
import logging
import os
from datetime import datetime, timedelta, timezone

import discord
from discord.ext import tasks

import cards
import db
from parsing import clean_expiration, is_expired

log = logging.getLogger("codeclaimer.refunds")

INLINE_MAX = 10
COALESCE_SECONDS = 60
DM_PACE_SECONDS = 3.0
DEPARTURE_GRACE = timedelta(days=7)
SWEEP_PACE_SECONDS = 0.3
SWEEP_FLAG = "refund_sweep_v1"
COLLECT_ID = "cc:refunds:collect"

_bot = None
_sweep_running = False
_sweep_tried = False
_started = False
_notified_this_boot: set[int] = set()


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

def init_tables() -> None:
    with db.get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS refunds (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id   INTEGER UNIQUE,
                sharer_id    INTEGER,
                sharer_name  TEXT,
                guild_id     INTEGER,
                guild_name   TEXT,
                item_name    TEXT NOT NULL,
                platform     TEXT NOT NULL DEFAULT '',
                product_code TEXT NOT NULL,
                expires_at   TEXT NOT NULL DEFAULT '',
                posted_at    TEXT,
                reason       TEXT NOT NULL,
                detail       TEXT NOT NULL DEFAULT '',
                status       TEXT NOT NULL DEFAULT 'queued',
                queued_at    TEXT NOT NULL,
                done_at      TEXT,
                notified_at  TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_refunds_status ON refunds (status, sharer_id)")
        db._add_columns(conn, "refunds", [("kind", "TEXT NOT NULL DEFAULT 'normal'")])
        conn.execute("""
            CREATE TABLE IF NOT EXISTS guild_departures (
                guild_id INTEGER PRIMARY KEY,
                name     TEXT,
                left_at  TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS known_guilds (
                guild_id   INTEGER PRIMARY KEY,
                name       TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        conn.commit()


def remember_guilds(guilds) -> None:
    rows = [(g.id, g.name, db.now_iso()) for g in guilds if getattr(g, "name", None)]
    if not rows:
        return
    with db.get_db() as conn:
        conn.executemany("INSERT OR REPLACE INTO known_guilds (guild_id, name, updated_at) VALUES (?, ?, ?)", rows)
        conn.commit()


def guild_name(guild_id: int | None) -> str:
    if not guild_id:
        return ""
    g = _bot.get_guild(guild_id) if _bot else None
    if g is not None:
        return g.name
    with db.get_db() as conn:
        row = conn.execute("SELECT name FROM known_guilds WHERE guild_id = ?", (guild_id,)).fetchone()
    return row[0] if row else ""


def _flag(key: str) -> int:
    with db.get_db() as conn:
        row = conn.execute("SELECT value FROM bot_stats WHERE key = ?", (key,)).fetchone()
    return int(row[0]) if row else 0


def _set_flag(key: str, value: int) -> None:
    with db.get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO bot_stats (key, value) VALUES (?, ?)", (key, value))
        conn.commit()


# ---------------------------------------------------------------------------
# Queue
# ---------------------------------------------------------------------------

def enqueue(gone: dict, reason: str, detail: str = "", kind: str = "normal") -> bool:
    """
    Queue one code that has already been removed from shared_codes.
    Test drops are never returned. Codes with no sharer on record can't go
    anywhere: the ledger notes them as no_sharer without keeping the code.
    """
    if gone.get("is_test"):
        return False
    status = "queued" if gone.get("sharer_id") else "no_sharer"
    with db.get_db() as conn:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO refunds
                (message_id, sharer_id, sharer_name, guild_id, guild_name, item_name, platform,
                 product_code, expires_at, posted_at, reason, detail, status, queued_at, kind)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (gone.get("message_id"), gone.get("sharer_id"), gone.get("sharer_name"), gone.get("guild_id"),
             guild_name(gone.get("guild_id")), gone.get("item_name") or "Code", gone.get("platform") or "",
             gone["product_code"] if gone.get("sharer_id") else "",   # nobody to return it to: keep no copy
             gone.get("expires_at") or "", gone.get("created_at"), reason, detail,
             status, db.now_iso(), kind),
        )
        conn.commit()
    if status == "no_sharer":
        log.info("Refund skipped msg=%s guild=%s reason=%s: no sharer on record",
                 gone.get("message_id"), gone.get("guild_id"), reason)
    return cur.rowcount == 1 and status == "queued"


def _rows(sql: str, args=()) -> list[dict]:
    with db.get_db() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


DELIVERED = ("sent", "collected")


def _mark(ids: list[int], status: str) -> None:
    """Update status. Once a code has reached its sharer it is blanked from the ledger: we keep that
    it went back, never the code itself. Held codes keep theirs, it's the only copy."""
    if not ids:
        return
    with db.get_db() as conn:
        if status in DELIVERED:
            conn.executemany("UPDATE refunds SET status = ?, done_at = ?, product_code = '' WHERE id = ?",
                             [(status, db.now_iso(), i) for i in ids])
        else:
            conn.executemany("UPDATE refunds SET status = ?, done_at = ? WHERE id = ?",
                             [(status, db.now_iso(), i) for i in ids])
        conn.commit()


# ---------------------------------------------------------------------------
# What the sharer sees
# ---------------------------------------------------------------------------

def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def reason_line(reason: str, name: str, detail: str, n: int) -> str:
    """One line per (reason, server) group, after the count."""
    where = name or ""
    if reason == "left":
        return (f"from **{where}**, which CodeClaimer is no longer in" if where
                else "from a server CodeClaimer is no longer in")
    if reason == "departed":
        return f"from **{where or 'a server'}**, which removed CodeClaimer"
    if reason == "no_server":
        return "from an old drop whose card is gone" if n == 1 else "from old drops whose cards are gone"
    if reason == "missing":
        base = "whose card was deleted" if n == 1 else "whose cards were deleted"
        return f"{base} in **{where}**" if where else base
    if reason == "hidden":
        place = f"a channel in **{where}**" if where else "a channel"
        return f"posted in {place} that CodeClaimer can no longer see"
    if reason == "cleared":
        return f"{detail or 'cleared as old codes'}" + (f" in **{where}**" if where else "")
    if reason == "deleted":
        base = "whose card was deleted" if n == 1 else "whose cards were deleted"
        return f"{base} in **{where}**" if where else base
    if reason == "withdrawn":
        return "withdrawn by a moderator" + (f" in **{where}**" if where else "")
    return detail or "returned to you"


def _short_date(iso: str | None) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%b %-d, %Y") if iso else ""
    except (ValueError, TypeError):
        return ""


def _item_line(r: dict) -> str:
    line = cards.item_label(r["item_name"], r.get("platform"))
    if clean_expiration(r.get("expires_at")) and is_expired(r.get("expires_at")):
        line += "  (expired)"
    return line


PRIVACY_LINE = ("Your codes stay private. CodeClaimer only stores them to deliver them. They never appear in "
                "logs or to moderators, and these are deleted from our records within a week of reaching you.")
PRIVACY_LINE_ONE = ("Your code stays private. CodeClaimer only stores codes to deliver them. They never appear in "
                    "logs or to moderators, and this one is deleted from our records within a week of reaching you.")


def build_message(items: list[dict]) -> dict:
    """
    Send kwargs for one sharer: content, embed and, past INLINE_MAX, a codes.txt file.
    Codes from the one time sweep get the apology version (approved by David, Dec 21 2026).
    """
    n = len(items)
    one = n == 1
    sweep = any(r.get("kind") == "sweep" for r in items)
    groups: dict[tuple, int] = {}
    for r in items:
        key = (r["reason"], r.get("guild_name") or "", r.get("detail") or "")
        groups[key] = groups.get(key, 0) + 1
    lines = [f"· {_plural(c, 'code')} {reason_line(reason, name, detail, c)}"
             for (reason, name, detail), c in sorted(groups.items(), key=lambda kv: -kv[1])]
    expired = sum(1 for r in items if clean_expiration(r.get("expires_at")) and is_expired(r.get("expires_at")))

    title = "↩️ Your code is back" if one else "↩️ Your codes are back"
    if sweep:
        desc = ("Sorry for the unexpected message.\n\n"
                + ("We cleaned up CodeClaimer's database and found a code you shared that went dark after server "
                   "changes and updates. Nobody claimed it, and its card can no longer be reached on the server, "
                   "so nobody can claim it now. Rather than leave it stuck, we're sending it back to you."
                   if one else
                   "We cleaned up CodeClaimer's database and found codes you shared that went dark after server "
                   "changes and updates. Nobody claimed them, and their cards can no longer be reached on the "
                   "server, so nobody can claim them now. Rather than leave them stuck, we're sending them back "
                   "to you.")
                + "\n\n**What happened**\n" + "\n".join(lines))
    else:
        desc = (("Nobody claimed this code, so it's yours again." if one
                 else f"Nobody claimed these {n} codes, so they're yours again.") + "\n\n" + "\n".join(lines))
    if expired:
        desc += ("\n\nIt has passed the expiry date set on the drop." if one else
                 f"\n\n{_plural(expired, 'code has', 'codes have')} passed the expiry date set on the drop.")

    inline = "\n\n".join(f"{_item_line(r)}\n{r['product_code']}" for r in items)
    use_file = n > INLINE_MAX or len(inline) > 1900
    if use_file:
        desc += "\n\nEvery code is in the attached file, ready to copy."
        content = f"Your {n} codes are in the file below."
    else:
        desc += "\n\nOn mobile, long-press the list above and tap Copy Text."
        content = inline
    if sweep:
        desc += ("\n\n" + ("It's yours again to use or share. Thanks for sharing it with your community."
                            if one else
                            "They're yours again to use or share. Thanks for sharing them with your community."))
    desc += "\n\n-# " + (PRIVACY_LINE_ONE if one else PRIVACY_LINE)
    if not sweep:
        desc += f"\n-# [Add CodeClaimer to your server]({cards.INVITE_URL})  ·  [Vote on Top.gg]({cards.VOTE_URL})"
    embed = discord.Embed(title=title, description=desc[:4000], color=cards.NAVY)

    kwargs = dict(content=content, embed=embed, allowed_mentions=cards.NO_MENTIONS)
    if use_file:
        kwargs["file"] = discord.File(io.BytesIO(codes_txt(items).encode("utf-8")), filename="codes.txt")
    return kwargs


def codes_txt(items: list[dict]) -> str:
    out = [f"CodeClaimer · {len(items)} unclaimed codes returned {datetime.now(timezone.utc):%b %-d, %Y}", ""]
    for r in items:
        out.append(_item_line(r))
        out.append(r["product_code"])
        meta = [m for m in (f"Posted {_short_date(r.get('posted_at'))}" if r.get("posted_at") else "",
                            r.get("guild_name") or "") if m]
        if meta:
            out.append(" · ".join(meta))
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Delivery
# ---------------------------------------------------------------------------

async def flush_once() -> None:
    """Send one DM to every sharer whose oldest queued code has waited the coalesce window."""
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=COALESCE_SECONDS)).isoformat()
    ready = _rows("SELECT DISTINCT sharer_id FROM refunds WHERE status = 'queued' AND queued_at <= ?", (cutoff,))
    for r in ready:
        sharer_id = r["sharer_id"]
        items = _rows("SELECT * FROM refunds WHERE status = 'queued' AND sharer_id = ? ORDER BY id", (sharer_id,))
        if not items:
            continue
        ids = [i["id"] for i in items]
        _mark(ids, "sending")
        delivered = False
        try:
            user = _bot.get_user(sharer_id) or await _bot.fetch_user(sharer_id)
            await user.send(**build_message(items))
            delivered = True
        except (discord.Forbidden, discord.NotFound):
            delivered = False
        except discord.HTTPException as e:
            # Anything else may be temporary: put them back and try next round.
            log.warning("Refund DM failed sharer=%s codes=%d: %s", sharer_id, len(items), e)
            _mark(ids, "queued")
            await asyncio.sleep(DM_PACE_SECONDS)
            continue
        _mark(ids, "sent" if delivered else "held")
        log.info("Refund %s sharer=%s codes=%d reasons=%s", "sent" if delivered else "held",
                 sharer_id, len(items), ",".join(sorted({i["reason"] for i in items})))
        await asyncio.sleep(DM_PACE_SECONDS)


@tasks.loop(seconds=30)
async def flush_loop():
    try:
        await flush_once()
    except Exception:
        log.exception("Refund flush failed")


def recover_sending() -> None:
    """A restart mid send leaves rows as 'sending'. They go back in the queue (a repeat beats a loss)."""
    with db.get_db() as conn:
        n = conn.execute("UPDATE refunds SET status = 'queued' WHERE status = 'sending'").rowcount
        conn.commit()
    if n:
        log.info("Refunds requeued after restart: %d", n)


# ---------------------------------------------------------------------------
# Held codes: one private note, then a button to collect them
# ---------------------------------------------------------------------------

def held_for(user_id: int) -> list[dict]:
    return _rows("SELECT * FROM refunds WHERE status = 'held' AND sharer_id = ? ORDER BY id", (user_id,))


async def maybe_notify(interaction: discord.Interaction) -> None:
    """Called for every interaction. Tells a sharer once about held codes, after their own reply."""
    try:
        uid = interaction.user.id
        if uid in _notified_this_boot:
            return
        data = interaction.data or {}
        if data.get("custom_id") == COLLECT_ID:
            return
        pending = _rows("SELECT id FROM refunds WHERE status = 'held' AND sharer_id = ? AND notified_at IS NULL",
                        (uid,))
        if not pending:
            return
        for _ in range(20):                      # wait for the command's own reply, up to 10 s
            if interaction.response.is_done():
                break
            await asyncio.sleep(0.5)
        else:
            return
        if interaction.response.type is discord.InteractionResponseType.modal:
            return                               # a form is open, try on their next interaction
        n = len(held_for(uid))
        view = discord.ui.View(timeout=None)
        view.add_item(discord.ui.Button(label=f"Get my {_plural(n, 'code')}", style=discord.ButtonStyle.primary,
                                        custom_id=COLLECT_ID))
        await interaction.followup.send(
            f"↩️ **{_plural(n, 'unclaimed code')} {'is' if n == 1 else 'are'} waiting for you.** "
            + ("It came back from a CodeClaimer drop nobody could claim" if n == 1
               else "They came back from CodeClaimer drops nobody could claim")
            + ", and I couldn't reach you by DM.",
            view=view, ephemeral=True,
        )
        with db.get_db() as conn:
            conn.executemany("UPDATE refunds SET notified_at = ? WHERE id = ?",
                             [(db.now_iso(), p["id"]) for p in pending])
            conn.commit()
        _notified_this_boot.add(uid)
        log.info("Refund note shown user=%s held=%d", uid, n)
    except discord.HTTPException:
        pass
    except Exception:
        log.exception("Refund note failed")


async def handle_collect(interaction: discord.Interaction) -> None:
    items = held_for(interaction.user.id)
    if not items:
        await interaction.response.send_message("Nothing waiting. Every returned code has reached you.",
                                                ephemeral=True)
        return
    await interaction.response.send_message(ephemeral=True, **build_message(items))
    _mark([i["id"] for i in items], "collected")
    log.info("Refund collected user=%s codes=%d", interaction.user.id, len(items))


# ---------------------------------------------------------------------------
# Servers that remove CodeClaimer
# ---------------------------------------------------------------------------

def on_guild_remove(guild: discord.Guild) -> None:
    with db.get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO guild_departures (guild_id, name, left_at) VALUES (?, ?, ?)",
                     (guild.id, guild.name, db.now_iso()))
        conn.commit()


def on_guild_join(guild: discord.Guild) -> None:
    remember_guilds([guild])
    with db.get_db() as conn:
        conn.execute("DELETE FROM guild_departures WHERE guild_id = ?", (guild.id,))
        conn.commit()


@tasks.loop(hours=1)
async def departures_loop():
    try:
        cutoff = (datetime.now(timezone.utc) - DEPARTURE_GRACE).isoformat()
        for dep in _rows("SELECT * FROM guild_departures WHERE left_at <= ?", (cutoff,)):
            if _bot.get_guild(dep["guild_id"]) is not None:      # added back without a join event
                with db.get_db() as conn:
                    conn.execute("DELETE FROM guild_departures WHERE guild_id = ?", (dep["guild_id"],))
                    conn.commit()
                continue
            rows = _rows("SELECT * FROM shared_codes WHERE guild_id = ? AND is_test = 0", (dep["guild_id"],))
            queued = 0
            for r in rows:
                gone = db.delete_code(r["message_id"])
                if gone and enqueue(gone, "departed"):
                    queued += 1
            with db.get_db() as conn:
                conn.execute("DELETE FROM guild_departures WHERE guild_id = ?", (dep["guild_id"],))
                conn.commit()
            log.info("Departure refund guild=%s name=%r codes=%d", dep["guild_id"], dep.get("name"), queued)
    except Exception:
        log.exception("Departure refunds failed")


# ---------------------------------------------------------------------------
# One time sweep of codes left behind
# ---------------------------------------------------------------------------

async def _card_state(row: dict, guild) -> str:
    """ok | missing | hidden for a code in a server CodeClaimer is in."""
    channel = guild.get_channel_or_thread(row.get("channel_id") or 0)
    if channel is None:
        try:
            channel = await _bot.fetch_channel(row["channel_id"])
        except discord.NotFound:
            return "missing"                     # the whole channel was deleted
        except (discord.Forbidden, discord.HTTPException):
            return "hidden"
    perms = channel.permissions_for(guild.me)
    if not (perms.view_channel and perms.read_message_history):
        return "hidden"
    try:
        await channel.fetch_message(row["message_id"])
        return "ok"
    except discord.NotFound:
        return "missing"
    except discord.Forbidden:
        return "hidden"


async def _orphan_state(row: dict) -> tuple[str, int | None]:
    """For v1 rows with no server id: (ok, guild_id) if the card still exists, else (no_server, None)."""
    if not row.get("channel_id"):
        return "no_server", None
    try:
        channel = _bot.get_channel(row["channel_id"]) or await _bot.fetch_channel(row["channel_id"])
        await channel.fetch_message(row["message_id"])
        gid = getattr(getattr(channel, "guild", None), "id", None)
        return ("ok", gid) if gid else ("no_server", None)
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        return "no_server", None


async def collect_left_behind() -> tuple[list[tuple[dict, str]], list[tuple[int, int]]]:
    """
    ([(row, reason)], [(message_id, guild_id) to backfill]). Reads only, changes nothing.
    Codes in servers that removed CodeClaimer recently are left to departures_loop.
    """
    joined = {g.id: g for g in _bot.guilds}
    recent = {r["guild_id"] for r in _rows("SELECT guild_id FROM guild_departures")}
    rows = _rows("SELECT * FROM shared_codes WHERE is_test = 0 ORDER BY guild_id, channel_id")
    found: list[tuple[dict, str]] = []
    backfill: list[tuple[int, int]] = []
    hidden_channels: dict[int, str] = {}
    for r in rows:
        gid = r.get("guild_id")
        if gid is None:
            state, real = await _orphan_state(r)
            if state == "ok":
                backfill.append((r["message_id"], real))
            else:
                found.append((r, "no_server"))
            await asyncio.sleep(SWEEP_PACE_SECONDS)
            continue
        if gid not in joined:
            if gid not in recent:
                found.append((r, "left"))
            continue
        ch = r.get("channel_id") or 0
        if ch in hidden_channels:                # one check per hidden or deleted channel is enough
            found.append((r, hidden_channels[ch]))
            continue
        state = await _card_state(r, joined[gid])
        if state != "ok":
            found.append((r, state))
            channel = joined[gid].get_channel_or_thread(ch)
            if channel is None or state == "hidden":
                hidden_channels[ch] = state
        await asyncio.sleep(SWEEP_PACE_SECONDS)
    return found, backfill


def _sweep_report(found: list[tuple[dict, str]], backfill: list[tuple[int, int]], mode: str) -> None:
    by_reason: dict[str, int] = {}
    by_guild: dict[tuple, int] = {}
    by_sharer: dict[int | None, list[str]] = {}
    for r, reason in found:
        by_reason[reason] = by_reason.get(reason, 0) + 1
        key = (r.get("guild_id"), reason)
        by_guild[key] = by_guild.get(key, 0) + 1
        by_sharer.setdefault(r.get("sharer_id"), []).append(reason)
    verb = "would return" if mode == "dry" else "returning"
    log.info("Refund sweep %s: %s %d codes to %d sharers %s, backfill server id on %d",
             mode.upper(), verb, len(found), len([s for s in by_sharer if s]), by_reason, len(backfill))
    for (gid, reason), n in sorted(by_guild.items(), key=lambda kv: -kv[1]):
        log.info("Refund sweep %s guild=%s name=%r reason=%s codes=%d", mode, gid, guild_name(gid) or "?",
                 reason, n)
    for sid, reasons in sorted(by_sharer.items(), key=lambda kv: -len(kv[1])):
        counts = {x: reasons.count(x) for x in sorted(set(reasons))}
        shape = "file" if len(reasons) > INLINE_MAX else "inline"
        log.info("Refund sweep %s sharer=%s codes=%d %s dm=%s", mode, sid or "none", len(reasons), counts,
                 shape if sid else "no sharer on record")


async def run_sweep() -> None:
    global _sweep_running, _sweep_tried
    mode = (os.getenv("REFUND_SWEEP") or "dry").strip().lower()
    if mode == "off" or _sweep_running or _sweep_tried:
        return                                   # once per boot, even if Discord reconnects
    if _flag(SWEEP_FLAG):
        return
    if not _bot.guilds or any(g.unavailable for g in _bot.guilds):
        log.warning("Refund sweep skipped: some servers are unavailable right now. It retries next boot.")
        return
    _sweep_running = _sweep_tried = True
    try:
        await asyncio.sleep(30)                  # let card refresh and the first loops settle
        found, backfill = await collect_left_behind()
        _sweep_report(found, backfill, mode)
        if mode != "live":
            log.info("Refund sweep DRY run done. Nothing was changed or sent. Set REFUND_SWEEP=live to run it.")
            return
        with db.get_db() as conn:
            conn.executemany("UPDATE shared_codes SET guild_id = ? WHERE message_id = ? AND guild_id IS NULL",
                             [(gid, mid) for mid, gid in backfill])
            conn.commit()
        queued = 0
        for r, reason in found:
            gone = db.delete_code(r["message_id"])   # None if someone claimed it during the sweep
            if gone and enqueue(gone, reason, kind="sweep"):
                queued += 1
        _set_flag(SWEEP_FLAG, 1)
        log.info("Refund sweep LIVE done: queued=%d backfilled=%d. DMs go out over the next minutes.",
                 queued, len(backfill))
    except Exception:
        log.exception("Refund sweep failed. Nothing is marked done, so it runs again next boot.")
    finally:
        _sweep_running = False


# ---------------------------------------------------------------------------
# Wiring
# ---------------------------------------------------------------------------

def bind(bot) -> None:
    global _bot
    _bot = bot


def start(bot) -> None:
    """Called from on_ready, which Discord can fire again after a reconnect. Recovery runs once per boot."""
    global _started
    bind(bot)
    remember_guilds(bot.guilds)
    if not _started:
        _started = True
        recover_sending()
    for loop in (flush_loop, departures_loop):
        if not loop.is_running():
            loop.start()
    asyncio.create_task(run_sweep())


def stats() -> dict:
    with db.get_db() as conn:
        rows = conn.execute("SELECT status, COUNT(*) FROM refunds GROUP BY status").fetchall()
    return {s: n for s, n in rows}
