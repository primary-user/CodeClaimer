# CodeClaimer

**Private, fair code drops and raffles for Discord communities.**

Share spare game keys and codes without posting them in public. A code stays hidden until someone claims it. Then it shows on their screen, only to them, with a copy in their DMs.

[![discord.py](https://img.shields.io/badge/discord.py-2.6-5865F2?logo=discord&logoColor=white)](https://discordpy.readthedocs.io)
[![Top.gg](https://img.shields.io/badge/Top.gg-Add%20Bot-FF3366)](https://top.gg/bot/1511758084194832495)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/artchemylabs)
[![Support Server](https://img.shields.io/badge/Discord-Support-5865F2?logo=discord&logoColor=white)](https://discord.gg/NSt5Rcm8VN)

## How it works

**First claim drops.** Run `/sharecode` or `/bulkshare`. A card goes up with a Claim button. The first member to press it (and answer the claim question, if your server uses one) gets the code privately. The card flips to Claimed.

**Raffles.** Run `/raffle`, paste one or more codes and pick how long entries stay open. Members press Enter. When time runs out, winners are picked at random, one code each. They get pinged and press Show my prize to see their code.

## Features

- **Codes stay private.** Shown only to the winner, on screen, so closed DMs never block a claim. A DM copy is sent when DMs are open.
- **Show my code.** The winner can bring their code back from the card any time.
- **Easy copy on mobile.** The bare code sits alone above the details card, in the private reveal and the DM, so a long press and Copy Text grabs it.
- **Welcome card.** Servers that add CodeClaimer get one short card with mod only buttons: Post a test drop, Open settings, How it works. Test drops use a fake code, expire in 24 hours and never count in stats.
- **Live status.** The profile shows servers and total codes dropped.
- **Raffles.** Up to 20 prizes, 1 minute to 14 days, random draw, restart safe.
- **Claim challenges.** Six modes to slow down bots, plus a 15 second lockout after a wrong answer.
- **One claim per bulk drop**, **role gate** and **per member cooldown**, all enforced in a single database transaction.
- **Withdraw code.** Right click a card, then Apps, then Withdraw code. Works on raffles too. The code goes back to the sharer. Deleted cards return the code as well.
- **Expiration.** A date (`12/31/2026`) or a length (`24h`, `7d`, `2w`). Cards show a live countdown and lock when time is up.
- **Animated claw tiles.** Each card shows the brand claw for its state: a light tile that teases the gift while live, a navy tile where the claw takes the gift and a check lands once claimed, and a grey empty claw when expired or withdrawn.
- **Resurfacing (mods only, off by default).** Mods pick channels in /settings > Resurfacing. When codes get buried, one small roundup card lists the 5 expiring soonest with a claim menu and a private Browse all list. Triggered by chat activity (Light, Standard, Busy) and or a fixed schedule (48 hours, 7, 14 or 30 days). Roundups over 25 codes can wait for a mod's Approve in a mod updates channel. Codes only resurface in the channel they were posted in.
- **Last call and raffle closing soon** posts in resurfacing channels.
- **60 day cleanup (off by default).** Deletes old unclaimed cards and sends the codes back to their sharers.
- **Codes always find their way back.** Unclaimed codes that leave a drop (cleanup, deleted cards, a mod's withdraw, a server removing CodeClaimer) go back to the sharer in one DM per person, never one per code, with the reason. More than 10 codes come as a codes.txt file. If the DM can't be delivered, the codes are held and the sharer gets a private Get my codes button the next time they use CodeClaimer. Codes from a server that removes CodeClaimer go back 7 days later, unless it's added back first. Codes always go to the sharer who posted them, never the server owner. Once a code reaches its sharer it is blanked from the refund ledger, and daily backups age out after 7 days.
- **Link blocking** in every field.
- **Claim log** for mods, including raffle wins.

## Commands

| Command | Who | What it does |
|---|---|---|
| `/sharecode` | Members or mods | Post one code as a claim card |
| `/bulkshare` | Members or mods | Post many codes, one card each |
| `/raffle` | Members or mods | Raffle one or more codes |
| `/settings` | Mods | Who can share and claim, claim challenge, cooldown |
| `/claimlog` | Mods | Who claimed what |
| `/help` | Everyone | How it works |
| Withdraw code | Sharer or mods | Message command on a card |

Mod means Administrator, Manage Server or Manage Messages. Sharing defaults to mods only.

## Bulk and raffle format

One code per line. Platform and expiration are optional.

```
Hollow Knight (Steam): ABC-123 | 12/31/2026
Celeste: DEF-456 | 7d
Minecraft Skin Pack (Xbox): GHI-789
```

## Settings

| Setting | Default | What it does |
|---|---|---|
| Who can share | Mods only | Who can post drops and raffles |
| One claim per bulk drop | On | One code per member per `/bulkshare` drop |
| Claim challenge | On, Easy | Question before claiming or entering a raffle |
| Who can claim | Everyone | Limit claiming and raffle entry to roles |
| Claim cooldown | Off | Minutes between claims per member |

Challenge modes: Easy, Medium, Hard, Difficulty Over Time, Periodic Table, Random.

## Project layout

| File | Purpose |
|---|---|
| `bot.py` | Startup, component router, background loops, events |
| `db.py` | SQLite schema, add only migrations, boot backup, the atomic claim |
| `cards.py` | Components V2 cards, private reveal, DM receipt |
| `claims.py` | Posting drops, claim flow, withdraw, deleted cards |
| `raffle.py` | Raffle form, entries, draw loop, cancel |
| `resurface.py` | Roundups, Browse all, approvals, last call, raffle reminders, 60 day cleanup |
| `refresh.py` | One time redraw of pre v2 cards |
| `welcome.py` | Welcome card and test drop for newly added servers |
| `botlists.py` | Server counts for Top.gg and other bot lists |
| `refunds.py` | Unclaimed codes going back to sharers, one DM each, held codes, the one time left behind sweep |
| `commands.py` | Slash commands and panels |
| `challenges.py` | Claim challenge generators |
| `parsing.py` | Input cleaning, link blocking, expirations, bulk format |
| `assets/` | Claw tiles, served to Discord from this repo |
| `tools/build_claw.py` | Rebuilds the claw tiles from `assets/codeclaimer_icon.jpg` |

## Running it

Railway, one worker, a volume mounted at `/app/data`.

| Variable | Purpose |
|---|---|
| `DISCORD_TOKEN` | Bot token |
| `DB_PATH` | `/app/data/codes.db` on Railway |
| `TOPGG_TOKEN` | Optional. Posts the server count to Top.gg |
| `DBL_TOKEN` | Optional. Server count to discordbotlist.com |
| `DBOTS_TOKEN` | Optional. Server count to discord.bots.gg |
| `DISCORDS_TOKEN` | Optional. Server count to discords.com (`DISCORDS_URL` overrides the endpoint) |
| `CLAW_TILES` | Optional. `0` hides the claw tiles |
| `REFUND_SWEEP` | `dry` (default) logs what the one time left behind sweep would return. `live` runs it once. `off` skips it |

On every boot the database is copied to `data/backups/` (newest 2 kept) before migrations run, plus one copy per day (newest 7 kept). Migrations only add tables and columns, so cards posted by any earlier version keep working.

Logs show one line per drop, claim, raffle entry, draw, join, leave and refund, plus a daily stats line listing every server with open codes and an expiry check on each boot.

Only changes to the bot's own files (`*.py` at the top level, `requirements.txt`, `Procfile`, `railway.json`) trigger a Railway deploy. Listing art, tools and docs don't restart the bot.

## License

MIT. Built by [Artchemy Labs](https://artchemylabs.com).

## Card rule

Every public card is built the same way, top to bottom. The full rule lives at the top of `cards.py`, and `cards.header()` builds the header for you.

1. **Header beside the claw tile**, three texts at most: a small caps label, the title with its fact lines, then a small credit line that says who shared or hosted and what happens next.
2. **The credit sits inside the header**, under the title. It never gets its own row below the tile.
3. **Title size**: large on cards people can act on, one step smaller on closed cards.
4. **Then** a separator, one row of buttons or one menu, and the small Add CodeClaimer link.
5. **Wording and color**: "Shared by" for codes, "Hosted by" for raffles. Sky for live, navy for claimed or drawn, slate for expired, withdrawn or cancelled.
