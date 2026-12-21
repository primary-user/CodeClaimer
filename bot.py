"""
CodeClaimer — private, fair code drops for Discord communities.

Entry point. Wires up logging, the database, slash commands, the component
router, and the background loops. Feature code lives in:
  db.py          storage, migrations, boot backup, atomic claim
  parsing.py     input cleaning, link blocking, expirations, bulk format
  challenges.py  claim challenges
  cards.py       what members see (cards, reveal, DM receipt)
  claims.py      posting drops and the claim flow
  raffle.py      raffle drops, entries and the draw
  refresh.py     one time redraw of pre v2 cards
  resurface.py   roundups, last call, raffle reminders, 60 day cleanup
  welcome.py     welcome card and test drop for newly added servers
  botlists.py    server counts for Top.gg and the other bot lists
  refunds.py     unclaimed codes going back to sharers, one DM each
  commands.py    slash commands and panels
"""
import asyncio
import logging
import os
import sys

import aiohttp
import discord
from discord.ext import commands, tasks

import botlists
import cards
import claims
import db
import raffle
import refresh
import refunds
import resurface
import welcome
from commands import ALL_COMMANDS
from parsing import clean_expiration, is_expired, parse_expiration_datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s: %(message)s",
    stream=sys.stdout,
)
logging.getLogger("discord").setLevel(logging.WARNING)
# CodeClaimer never joins voice. This stops the PyNaCl warning on every boot.
discord.VoiceClient.warn_nacl = False
log = logging.getLogger("codeclaimer")

BOT_TOKEN = os.getenv("DISCORD_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("Missing DISCORD_TOKEN environment variable.")


class CodeBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix=commands.when_mentioned, intents=discord.Intents.default(),
                         help_command=None)
        self.http_session: aiohttp.ClientSession | None = None

    async def setup_hook(self):
        db.backup_db()
        db.init_db()
        raffle.init_tables()
        raffle.recover_stuck()
        refresh.init_table()
        resurface.init_tables()
        welcome.init_table()
        refunds.init_tables()
        refunds.bind(self)
        await cards.ensure_emojis(self)
        claims.bind(self)
        self.http_session = aiohttp.ClientSession()
        for cmd in ALL_COMMANDS:
            self.tree.add_command(cmd)
        try:
            synced = await self.tree.sync()
            log.info("Slash commands synced: %d", len(synced))
        except discord.HTTPException as e:
            log.warning("Command sync failed: %s", e)

    async def close(self):
        if self.http_session:
            await self.http_session.close()
        await super().close()


bot = CodeBot()


# ---------------------------------------------------------------------------
# Component router
# ---------------------------------------------------------------------------
# Claim and reveal buttons are routed here by custom_id instead of registered
# persistent views. One handler then serves every card ever posted, whatever
# its layout, and survives restarts.

ROUTES = {
    cards.CLAIM_CUSTOM_ID:  claims.handle_claim_click,
    cards.MYCODE_CUSTOM_ID: claims.handle_show_my_code,
    raffle.ENTER_CUSTOM_ID: raffle.handle_enter,
    raffle.HOST_CUSTOM_ID:  raffle.handle_host_leftovers,
    resurface.PICK_ID:      resurface.handle_pick,
    refunds.COLLECT_ID:     refunds.handle_collect,
}

# custom_id prefix -> handler(interaction, suffix). The suffix carries an id.
PREFIX_ROUTES = [
    ("cc:raffle:enter:",          lambda i, x: raffle.handle_enter(i, int(x))),
    (resurface.CLAIMREF_PREFIX,   resurface.handle_claim_ref),
    (resurface.BROWSE_PREFIX,     resurface.handle_browse),
    (resurface.APPROVE_PREFIX,    lambda i, x: resurface.handle_approval(i, x, True)),
    (resurface.SKIP_PREFIX,       lambda i, x: resurface.handle_approval(i, x, False)),
]
ROUTES.update({
    welcome.TEST_ID:     welcome.handle_test,
    welcome.SETTINGS_ID: welcome.handle_settings,
    welcome.HELP_ID:     welcome.handle_help,
})


@bot.event
async def on_interaction(interaction: discord.Interaction):
    if interaction.type in (discord.InteractionType.application_command, discord.InteractionType.component):
        asyncio.create_task(refunds.maybe_notify(interaction))
    if interaction.type is not discord.InteractionType.component:
        return
    custom_id = (interaction.data or {}).get("custom_id", "")
    handler = ROUTES.get(custom_id)
    if handler is None:
        for prefix, fn in PREFIX_ROUTES:
            if custom_id.startswith(prefix):
                suffix = custom_id[len(prefix):]
                handler = lambda i, fn=fn, suffix=suffix: fn(i, suffix)  # noqa: E731
                break
    if handler is None:
        return
    try:
        await handler(interaction)
    except Exception:
        log.exception("Component failed custom_id=%s guild=%s user=%s",
                      custom_id, interaction.guild_id, interaction.user.id)
        try:
            text = "Something went wrong. Try again in a moment."
            if interaction.response.is_done():
                await interaction.followup.send(text, ephemeral=True)
            else:
                await interaction.response.send_message(text, ephemeral=True)
        except discord.HTTPException:
            pass


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: Exception):
    log.error("Command /%s failed guild=%s: %r",
              interaction.command.name if interaction.command else "?", interaction.guild_id, error,
              exc_info=error)
    try:
        text = "Something went wrong. Try again in a moment."
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)
    except discord.HTTPException:
        pass


# ---------------------------------------------------------------------------
# Background loops
# ---------------------------------------------------------------------------

@tasks.loop(minutes=5)
async def expire_unclaimed_codes():
    try:
        claims.prune_memory()
        expired = [r for r in db.codes_with_expiry() if is_expired(r["expires_at"])]
        if expired:
            log.info("Expiring %d code(s)", len(expired))
        for row in expired:
            await claims.mark_expired(row)
            await asyncio.sleep(0.4)
    except Exception:
        log.exception("Expiration loop failed")


@tasks.loop(minutes=30)
async def post_topgg_stats():
    """Server count to Top.gg and every other bot list with a token set."""
    await botlists.post_all(bot.http_session, bot.user.id, len(bot.guilds))


@tasks.loop(minutes=30)
async def update_presence():
    """Status next to the avatar and on the profile: "42 servers · 1,134 codes dropped" (HotDrop style)."""
    try:
        servers, dropped = len(bot.guilds), db.codes_dropped_total()
        text = f"{servers:,} servers · {dropped:,} codes dropped"
        if text != getattr(bot, "_presence_text", None):
            await bot.change_presence(activity=discord.CustomActivity(name=text))
            bot._presence_text = text
            log.info("Presence updated: %s", text)
    except Exception:
        log.exception("Presence update failed")


@tasks.loop(hours=24)
async def daily_stats():
    try:
        s = db.usage_stats()
        s.update({f"refunds_{k}": v for k, v in refunds.stats().items()})
        log.info("Stats guilds=%d %s", len(bot.guilds), " ".join(f"{k}={v}" for k, v in s.items()))
        db.daily_backup()
        for r in db.live_code_breakdown(limit=None):
            g = bot.get_guild(r["guild_id"] or 0)
            log.info("Live codes guild=%s name=%r members=%s codes=%d channels=%d with_expiry=%d oldest=%s newest=%s",
                     r["guild_id"], g.name if g else "(left)", g.member_count if g else "-", r["n"],
                     r["channels"], r["with_expiry"], (r["oldest"] or "")[:10], (r["newest"] or "")[:10])
    except Exception:
        log.exception("Stats failed")


for loop in (expire_unclaimed_codes, post_topgg_stats, daily_stats, update_presence):
    @loop.before_loop
    async def _wait_ready():
        await bot.wait_until_ready()


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

@bot.event
async def on_ready():
    db.seed_guild_settings([g.id for g in bot.guilds])
    welcome.mark_existing([g.id for g in bot.guilds])
    members = sum(g.member_count or 0 for g in bot.guilds)
    log.info("Logged in as %s (%d) guilds=%d members=%d db=%s",
             bot.user, bot.user.id, len(bot.guilds), members, db.DB_PATH)
    for loop in (expire_unclaimed_codes, post_topgg_stats, daily_stats, update_presence):
        if not loop.is_running():
            loop.start()
    raffle.start(bot)
    resurface.start(bot)
    refunds.start(bot)
    asyncio.create_task(refresh.run(bot))
    if not getattr(bot, "_expiry_reported", False):
        bot._expiry_reported = True
        expiry_report()


def expiry_report() -> None:
    """Once per boot: open codes with an expiry the bot can read, and the ones it can't.
    Unreadable ones never expire on their own. Logs message ids and the raw text, never codes."""
    try:
        rows = db.codes_with_expiry()
        readable = [r for r in rows if parse_expiration_datetime(r["expires_at"]) is not None]
        unreadable = [r for r in rows if clean_expiration(r["expires_at"]) and r not in readable]
        overdue = sum(1 for r in readable if is_expired(r["expires_at"]))
        log.info("Expiry check: %d open codes with an expiry, %d readable (%d overdue, expire within 5 minutes), "
                 "%d unreadable", len(rows), len(readable), overdue, len(unreadable))
        for r in readable[:50]:
            log.info("Expiry check readable msg=%d expires=%r", r["message_id"], r["expires_at"])
        for r in unreadable:
            log.info("Expiry check UNREADABLE msg=%d expires=%r", r["message_id"], r["expires_at"])
    except Exception:
        log.exception("Expiry check failed")


@bot.event
async def on_guild_join(guild: discord.Guild):
    db.seed_guild_settings([guild.id])
    refunds.on_guild_join(guild)
    log.info("Joined guild=%d name=%r members=%s total_guilds=%d",
             guild.id, guild.name, guild.member_count, len(bot.guilds))
    await welcome.on_guild_join(guild)
    await update_presence()


@bot.event
async def on_guild_remove(guild: discord.Guild):
    log.info("Left guild=%d name=%r members=%s live_codes=%d total_guilds=%d",
             guild.id, guild.name, guild.member_count, db.live_codes_in_guild(guild.id), len(bot.guilds))
    refunds.on_guild_remove(guild)   # codes go back to sharers in 7 days unless CodeClaimer is added back
    await update_presence()


@bot.event
async def on_message(message: discord.Message):
    resurface.on_message(message)


@bot.event
async def on_raw_message_delete(payload: discord.RawMessageDeleteEvent):
    await claims.on_card_deleted(payload.message_id)


@bot.event
async def on_raw_bulk_message_delete(payload: discord.RawBulkMessageDeleteEvent):
    for message_id in payload.message_ids:
        await claims.on_card_deleted(message_id)


async def main():
    async with bot:
        await bot.start(BOT_TOKEN)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Bot stopped.")
