"""Build listing/topgg/long-description.html. Spacing system: no <p> or <br/>.
Section headers carry 88 units above and 32 below. sp-32 separates blocks inside a section."""
INV = "https://discord.com/oauth2/authorize?client_id=1511758084194832495&permissions=84992&integration_type=0&scope=bot+applications.commands"
VOTE = "https://top.gg/bot/1511758084194832495/vote"
REF = "469e3d4e2a28141d9eafc2fc5c90886b40591346"  # commit holding the current graphics, pinned so caches never serve stale art
B = f"https://raw.githubusercontent.com/primary-user/CodeClaimer/{REF}/listing/"
T = B + "topgg/"
W = 'width="100%" style="width:100%;"'
out = []
add = out.append

def img(src, alt, href=None, extra=""):
    tag = f'<img src="{src}" alt="{alt}" {W}{extra} />'
    if href:
        add(f'<div><a href="{href}">{tag}</a></div>')
    else:
        add(tag)

def sp(n=32):
    add(f'<img src="{T}sp-{n}.svg" alt="" {W} />')

def header(f, alt):
    add(f'<img src="{T}{f}" alt="{alt}" {W} />')

def text(html, center=False):
    add(f'<div{" align=\"center\"" if center else ""}>{html}</div>')

def table(head, rows, widths):
    """Top.gg strips cellpadding, so columns get gutter cells and rows get spacer rows."""
    n = len(head)
    gut = '<td width="3%"></td>'
    span = 2 * n - 1
    gap = f'<tr><td colspan="{span}"><img src="{T}sp-16.svg" alt="" {W} /></td></tr>'
    def row(cells, tag):
        parts = []
        for i, c in enumerate(cells):
            w = widths[i] if tag == "th" and widths[i] else None
            attrs = ' align="left"' + (f' width="{w}"' if w else "") + ('' if tag == "th" else ' valign="top"')
            parts.append(f"<{tag}{attrs}>{c}</{tag}>")
        return "<tr>" + gut.join(parts) + "</tr>"
    lines = [row(head, "th")]
    for r in rows:
        lines.append(gap)
        lines.append(row(r, "td"))
    add('<table width="100%">\n' + "\n".join(lines) + "\n</table>")


add("<!-- CodeClaimer, Top.gg long description (v3, Dec 2026). Built by tools/topgg/build_html.py, graphics by tools/topgg/gen.py -->")
img(T + "hero.svg", "CodeClaimer. One code. One winner. Zero chaos. Private code drops and raffles for Discord.", INV)
sp()
bt = lambda f, a, h: f'<a href="{h}"><img src="{T}{f}" alt="{a}" width="100%" style="width:100%;max-width:300px;" /></a>'
add('<table width="100%">\n'
    f'<tr><td width="50%" align="center">{bt("btn-add.svg", "Add to Discord", INV)}</td><td width="50%" align="center">{bt("btn-vote.svg", "Vote on Top.gg", VOTE)}</td></tr>\n'
    f'<tr><td width="50%" align="center">{bt("btn-support.svg", "Support server", "https://discord.gg/NSt5Rcm8VN")}</td><td width="50%" align="center">{bt("btn-kofi.svg", "Support on Ko-fi", "https://ko-fi.com/artchemylabs")}</td></tr>\n</table>')
sp()
text("<strong>Share spare game keys, access codes and digital products without posting them in public.</strong><br/>"
     "The code stays hidden on a claim card until one member claims it. Then it shows up on their screen and nobody else's.", center=True)
sp()
img(T + "stats.svg", "1 winner per code. 6 challenge modes. 20 prizes per raffle. 0 codes shown in public.")

header("h-how.svg", "01 How it works")
img(T + "steps.svg", "Step 1, share a code with /sharecode, /bulkshare or /raffle. Step 2, a claim card goes live with the claw. Step 3, only the winner sees the code and the card flips to Claimed.")
sp()
text("Turn on claim challenges and members answer a quick question before they win. Closed DMs never block a claim. The code shows on screen first, and a copy follows in DMs.")

header("h-drop.svg", "02 Three ways to drop")
table(["Single drop", "Bulk drop", "Raffle"], [[
    "Run <code>/sharecode</code> for one code. A claim card posts instantly and the first claimer gets it.",
    "Run <code>/bulkshare</code> and paste one code per line. Each code gets its own card. Add a message above the drop, like a role ping.",
    "Run <code>/raffle</code> with up to 20 codes and an entry window from 1 minute to 14 days. Winners are drawn at random and pinged. Unused codes go back to the host."]],
    ["31%", "31%", None])
sp()
g = lambda f, a: f'<img src="{B}{f}" alt="{a}" width="100%" style="width:100%;border-radius:12px;" />'
add('<table width="100%">\n<tr>'
    f'<td width="49%" valign="top">{g("codeclaimer-1.jpg", "A CodeClaimer claim card for Hollow Knight on Steam with a Claim code button")}</td>'
    '<td width="2%"></td>'
    f'<td width="49%" valign="top">{g("codeclaimer-3.jpg", "A CodeClaimer raffle card with three prizes and an Enter button")}</td>'
    '</tr>\n</table>')

header("h-reveal.svg", "03 Private reveal")
img(B + "codeclaimer-2.jpg", "The claimed card and the private reveal that only the winner can see", extra=' style="width:100%;border-radius:12px;"'.replace(' style="width:100%;border-radius:12px;"', ''))
sp()
text("The winner presses <strong>Claim code</strong> and the code appears on their screen only. On mobile the bare code sits alone above the card, so long press and Copy Text grabs just the code. Lost it? <strong>Show my code</strong> on the card brings it back any time.")

header("h-buried.svg", "04 No code gets buried")
img(B + "codeclaimer-4.jpg", "A resurfacing roundup listing codes still open in a channel")
sp()
table(["Feature", "What it does"], [
    ["<strong>Resurfacing</strong>", "When chat moves on, one small roundup lists the codes still open in that channel. Runs on chat activity, on a schedule (every 48 hours, 7 days, 14 days or monthly), or both"],
    ["<strong>Last call</strong>", "Codes get one more push 24 hours before they expire. Raffles get a closing soon note an hour before the draw"],
    ["<strong>Mod approval</strong>", "Big roundups wait for a mod to approve them before they post"],
    ["<strong>60 day cleanup</strong>", "Optional. Clears cards older than 60 days and DMs each code back to the person who shared it"],
    ["<strong>Welcome card</strong>", "New servers get a setup card with a test drop button, so mods can try CodeClaimer safely"]], ["28%", None])
sp()
text("<em>Resurfacing and cleanup are mod only, off by default, and set per channel.</em>")

header("h-protect.svg", "05 Protections")
table(["Protection", "What it does"], [
    ["<strong>One winner, guaranteed</strong>", "Every claim runs in a single database transaction, so a code only ever goes to one person, no matter how many click at once"],
    ["<strong>Claim challenges</strong>", "Six question modes stop bots and autoclickers. A wrong answer locks that member out of the card for 15 seconds"],
    ["<strong>Role gate</strong>", "Limit claiming and raffle entry to members with certain roles"],
    ["<strong>One per bulk drop</strong>", "Stop any single member from taking several codes from the same drop"],
    ["<strong>Claim cooldown</strong>", "Set a minimum wait between claims per member"],
    ["<strong>Expiration</strong>", "Set a date like 12/31/2026 or a length like 24h or 7d. Cards show a live countdown and lock on their own"],
    ["<strong>Withdraw anytime</strong>", "Posted the wrong code? Right click the card, then Apps › Withdraw code, and it comes straight back to you"],
    ["<strong>Anti phishing</strong>", "Links are blocked in every field"]], ["28%", None])

header("h-challenge.svg", "06 Claim challenges")
text("Pick a mode in <code>/settings</code> so claiming takes more than fast fingers.")
sp()
table(["Mode", "The question"], [
    ["<strong>Easy</strong>", "Simple addition or subtraction"],
    ["<strong>Medium</strong>", "Order of operations, answer under 100"],
    ["<strong>Hard</strong>", "Solve for x"],
    ["<strong>Difficulty over time</strong>", "Starts Hard and gets easier the longer a drop sits, down to Easy"],
    ["<strong>Periodic table</strong>", "Pick the symbol for a named element"],
    ["<strong>Random</strong>", "A different mode for every claim"]], ["28%", None])

header("h-mod.svg", "07 Mod tools")
table(["<code>/settings</code>", "<code>/claimlog</code>"], [[
    "One panel with two tabs. <strong>Drops</strong> sets who can share and claim, One per bulk drop, the claim challenge and the cooldown. <strong>Resurfacing and cleanup</strong> runs roundups, last calls and the 60 day cleanup per channel. Changes save instantly.",
    "See who claimed or won what. Filter by member, by item, or both. Raffle wins are marked."]], ["58%", None])

header("h-commands.svg", "08 Commands")
table(["Command", "What it does"], [
    ["<code>/sharecode</code>", "Share a single code as a claim card"],
    ["<code>/bulkshare</code>", "Share many codes at once, one card each"],
    ["<code>/raffle</code>", "Raffle up to 20 codes with random winners"],
    ["<code>/settings</code>", "All server settings in one panel (mods only)"],
    ["<code>/claimlog</code>", "Claim and raffle history, filterable by member or item (mods only)"],
    ["<code>/help</code>", "How CodeClaimer works"],
    ["<strong>Withdraw code</strong>", "Right click a drop or raffle, then Apps, to take it back (sharer or mods)"]], ["28%", None])

sp(88)
img(T + "cta.svg", "Got spare keys? Let the claw handle it. Add CodeClaimer.", INV)
sp(64)
text("<strong>Built by Artchemy Labs</strong><br/>Tools for Discord communities, built and run by one person.", center=True)
sp()
text(f'<a href="{VOTE}">Vote on Top.gg</a> &nbsp;·&nbsp; <a href="https://ko-fi.com/artchemylabs">Support on Ko-fi</a> &nbsp;·&nbsp; <a href="https://artchemylabs.com/">artchemylabs.com</a>', center=True)

open("listing/topgg/long-description.html", "w").write("\n".join(out) + "\n")
print(len("\n".join(out)))
