"""Terminal layout for the WIP scrapers · "night race" theme.

Every line the scrapers print goes through here so the look stays
consistent across filling.py, loss.py and komponen.py. The theme borrows
from a race under floodlights: neon red on dark asphalt, start lights as
the spinner, red/white kerbs, and timing-screen sector colours
(purple = best so far, green = ok, yellow = warning, red = fail):

    ▍ T1  SESI  ━━━━━━━━━━━━━━━━━━━━━━━━━━━

      laporan    Loss
      tanggal    2026-11-16

    ┏━ LOSS ━━━━━━━━━━━━━━━━━━━━━━━━━━━ 15 bagian
    ┃
    ┃  ▰▰▰  LAP  1/15  CUTTING 2          12 baris
    ┃  ▱▱▱  LAP  2/15  TAMBAH PART        kosong
    ┃  ▰▰▰  LAP  3/15  RE-CASTING         ⚑ halaman error
    ┃
    ┗━ ▚▚▚ selesai   14/15 bagian   245 baris   1m02s
"""

import os
import sys
import time

from datetime import datetime

from rich.console import Console
from rich.live import Live
from rich.markup import escape
from rich.table import Table
from rich.text import Text
from rich.theme import Theme


def _force_utf8(stream):
    """Make redirected output UTF-8 so symbols like ✓ ✗ · never crash.

    When output is not a terminal (e.g. piped to a log file), Rich falls
    back to the stream encoding, which on Windows is often cp1252.
    """

    reconfigure = getattr(stream, "reconfigure", None)

    if reconfigure is None:
        return

    try:
        reconfigure(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        pass


_force_utf8(sys.stdout)
_force_utf8(sys.stderr)


# ============================================================
# NIGHT RACE PALETTE
# ============================================================
#
# The scrapers write plain colour names in their markup ([cyan], [dim],
# [bold white] ...). The theme remaps exactly those names, so every
# script picks up the palette without changing its own markup.

NEON_RED = "#FF2E3B"      # taillights / team colour
DEEP_RED = "#7A0E1C"      # logo shadow
TRACK_EDGE = "#4A1A24"    # gutter and rules along the track
FLOODLIGHT = "#F4F6FB"    # bright white under the lights
ASPHALT = "#5E6A86"       # muted blue-grey text
LED_BLUE = "#3DD9FF"      # trackside LED boards
SECTOR_PURPLE = "#B65CFF"
SECTOR_GREEN = "#2BF58A"
FLAG_YELLOW = "#FFD23F"

THEME = Theme({
    "red": NEON_RED,
    "green": SECTOR_GREEN,
    "yellow": FLAG_YELLOW,
    "cyan": LED_BLUE,
    "purple": SECTOR_PURPLE,
    "dim": ASPHALT,
    "bold white": f"bold {FLOODLIGHT}",
    "track": TRACK_EDGE,
})

console = Console(theme=THEME)


AUTHOR = "yuxxeun"
TAGLINE = "Routine scraper · Selenium / Chrome → Excel"

# Width of rules and block headers. Kept modest so the layout looks the
# same on wide terminals.
LAYOUT_WIDTH = 64

GUTTER = "[track]┃[/track]"


def _width():
    return max(30, min(console.width, LAYOUT_WIDTH))


def format_duration(seconds):
    """Format seconds as '1h02m', '8m03s' or '12s'."""

    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)

    if hours:
        return f"{hours}h{minutes:02d}m"

    if minutes:
        return f"{minutes}m{secs:02d}s"

    return f"{secs}s"


def first_line(text, limit=70):
    """Shorten long Selenium messages to a single readable line."""

    text = str(text or "").strip()
    line = text.splitlines()[0] if text else ""

    if len(line) > limit:
        line = line[: limit - 1] + "…"

    return line


# ============================================================
# BANNER
# ============================================================

_LETTERS = {
    "W": [
        "██╗    ██╗",
        "██║    ██║",
        "██║ █╗ ██║",
        "██║███╗██║",
        "╚███╔███╔╝",
        " ╚══╝╚══╝ ",
    ],
    "I": [
        "██╗",
        "██║",
        "██║",
        "██║",
        "██║",
        "╚═╝",
    ],
    "P": [
        "██████╗ ",
        "██╔══██╗",
        "██████╔╝",
        "██╔═══╝ ",
        "██║     ",
        "╚═╝     ",
    ],
}

# Speed streaks drawn to the left of the logo, one per row.
_STREAKS = ["    ━━", "  ━━━━", "━━━━━━", "━━━━━━", "  ━━━━", "    ━━"]

# Logo rows fade from bright neon at the top to deep red at the bottom,
# like a light trail at night.
_LOGO_SHADES = ["#FF5A66", "#FF2E3B", "#F01F2E", "#D91526", "#BF0F21", "#A00B1C"]


def kerb(width=None):
    """▀▀▀▀ red/white kerb stripe."""

    width = width or _width()
    text = Text("  ")

    for index in range(max(4, width - 2) // 3):
        text.append("▀▀▀", style=NEON_RED if index % 2 == 0 else FLOODLIGHT)

    console.print(text, no_wrap=True, overflow="crop")


def start_lights(label="LIGHTS OUT"):
    """  ● ● ● ● ●  LIGHTS OUT"""

    text = Text("  ")
    for _ in range(5):
        text.append("● ", style=f"bold {NEON_RED}")
    text.append(f" {label}", style=f"bold {FLOODLIGHT}")
    console.print(text, no_wrap=True, overflow="crop")


def banner(report, word="WIP"):
    """Print the WIP logo under the lights, author and the report."""

    rows = [
        "".join(_LETTERS[ch][row] for ch in word)
        for row in range(6)
    ]

    console.print()
    start_lights()
    console.print()

    streak_width = len(_STREAKS[0]) + 1

    if console.width >= len(rows[0]) + streak_width + 4:

        for index, row in enumerate(rows):
            text = Text("  ")
            text.append(_STREAKS[index], style=TRACK_EDGE)
            text.append(" ")
            for char in row:
                # Solid blocks glow, box-drawing "shadow" stays dark.
                text.append(
                    char,
                    style=f"bold {_LOGO_SHADES[index]}" if char == "█" else DEEP_RED,
                )
            console.print(text, no_wrap=True, overflow="crop")

    else:
        console.print(f"  [bold red]{word}[/bold red]")

    console.print()
    kerb()
    console.print()
    console.print(
        f"  [dim]by[/dim] [bold white]{AUTHOR}[/bold white]"
        f"   [red]◆[/red]   [bold white]{escape(report.upper())}[/bold white]"
        f"   [dim]· night race[/dim]"
    )
    console.print(f"  [dim]{TAGLINE}[/dim]")


# ============================================================
# SECTIONS & FIELDS
# ============================================================

_turn = 0


def section(title):
    """▍ T1  TITLE  ━━━━━━━━━━━━━━━━━

    Each section is the next numbered turn of the lap.
    """

    global _turn
    _turn += 1

    turn = f"T{_turn}"
    name = str(title).upper()
    used = 2 + len(turn) + 2 + len(name) + 2
    fill = "━" * max(4, _width() - used)

    console.print()
    console.print(
        f"[bold red]▍[/bold red] [dim]{turn}[/dim]  "
        f"[bold white]{escape(name)}[/bold white]  [track]{fill}[/track]",
        no_wrap=True,
        overflow="crop",
    )
    console.print()


def field(label, value):
    """  label      value"""

    console.print(f"  [dim]{label:<10}[/dim] {value}")


def ok(message, detail=""):
    """  ✓  message  detail"""

    suffix = f"   [dim]{detail}[/dim]" if detail else ""
    console.print(f"  [green]✓[/green]  {message}{suffix}")


def fail(message, detail=""):
    """  ✗  message
         detail"""

    console.print(f"  [red]✗[/red]  {message}")

    if detail:
        console.print(f"     [dim]{escape(first_line(detail))}[/dim]")


def warn(message):
    """  ⚑  message   (yellow flag)"""

    console.print(f"  [yellow]⚑[/yellow]  {message}")


def ask_date():
    """Ask for a YYYY-MM-DD date; empty input means today."""

    today = datetime.today().strftime("%Y-%m-%d")

    console.print()

    while True:

        value = console.input(
            f"  [bold red]▶[/bold red] [bold white]tanggal[/bold white] "
            f"[dim](YYYY-MM-DD · enter = {today})[/dim] [red]›[/red] "
        ).strip()

        if not value:
            return today

        try:
            datetime.strptime(value, "%Y-%m-%d")
            return value
        except ValueError:
            console.print(
                f"    [red]✗[/red] [dim]format salah: {escape(value)}[/dim]"
            )


# ============================================================
# SCRAPE BLOCK
# ============================================================

def _counter(number, total):
    width = len(str(total))
    return f"LAP {number:>{width}}/{total}"


# Most rows seen in the current block. A new high shows in purple, like
# the fastest sector on a timing screen.
_best_rows = 0


def block_header(name, right=""):
    """
    ┏━ LOSS ━━━━━━━━━━━━━━━━━━━━ 15 bagian
    ┃
    """

    global _best_rows
    _best_rows = 0

    used = 3 + len(name) + 2 + len(right)
    fill = "━" * max(2, _width() - used)

    console.print(
        f"[red]┏━[/red] [bold white]{escape(name)}[/bold white] "
        f"[track]{fill}[/track] [dim]{escape(right)}[/dim]",
        no_wrap=True,
        overflow="crop",
    )
    console.print(GUTTER)


def _item(bar, number, total, name, detail, name_style=""):
    label = f"{escape(name):<20}"
    if name_style:
        label = f"[{name_style}]{label}[/{name_style}]"

    console.print(
        f"{GUTTER}  {bar}  [dim]{_counter(number, total)}[/dim]  "
        f"{label} {detail}",
        no_wrap=True,
        overflow="ellipsis",
    )


def item_ok(number, total, name, rows):
    global _best_rows

    if rows > _best_rows:
        _best_rows = rows
        _item(
            "[purple]▰▰▰[/purple]", number, total, name,
            f"[bold purple]{rows}[/bold purple] [dim]baris[/dim]",
        )
    else:
        _item(
            "[green]▰▰▰[/green]", number, total, name,
            f"[green]{rows}[/green] [dim]baris[/dim]",
        )


def item_empty(number, total, name):
    _item("[track]▱▱▱[/track]", number, total, name, "[dim]kosong[/dim]", "dim")


def item_warn(number, total, name, reason):
    _item(
        "[yellow]▰▰▰[/yellow]", number, total, name,
        f"[yellow]⚑ {escape(reason)}[/yellow]",
    )


def item_fail(number, total, name, reason):
    _item(
        "[red]▰▰▰[/red]", number, total, name,
        f"[dim]{escape(first_line(reason, 50))}[/dim]", "red",
    )


def block_note(message, icon="!", color="yellow"):
    """┃       ! message"""

    console.print(
        f"{GUTTER}       [{color}]{icon}[/{color}]  [dim]{message}[/dim]",
        no_wrap=True,
        overflow="ellipsis",
    )


def block_footer(done, total, rows, empty, failed, duration):
    """
    ┃
    ┗━ ▚▚▚ selesai   14/15 bagian   245 baris   1 kosong   1m02s
    """

    if failed:
        flag = "[yellow]⚑ sebagian[/yellow]"
    elif rows:
        flag = "[bold white]▚▚▚[/bold white] [green]selesai[/green]"
    else:
        flag = "[yellow]⚑ kosong[/yellow]"

    extras = []
    if empty:
        extras.append(f"[dim]{empty} kosong[/dim]")
    if failed:
        extras.append(f"[red]{failed} gagal[/red]")

    console.print(GUTTER)
    console.print(
        f"[red]┗━[/red] {flag}   "
        f"[bold white]{done}/{total} bagian[/bold white]   "
        f"[bold white]{rows}[/bold white] [dim]baris[/dim]   "
        + ("   ".join(extras) + "   " if extras else "")
        + f"[cyan]{format_duration(duration)}[/cyan]",
        no_wrap=True,
        overflow="ellipsis",
    )


# ============================================================
# ACTIVITY SPINNER
# ============================================================

class _StartLights:
    """Spinner made of the five start lights filling up, then going out."""

    # Number of lights on in each frame; the last frame is lights out.
    FRAMES = [0, 1, 2, 3, 4, 5, 5, 5, 0]
    INTERVAL = 0.16

    def __init__(self):
        self.text = Text()

    def __rich__(self):
        tick = int(time.monotonic() / self.INTERVAL)
        lit = self.FRAMES[tick % len(self.FRAMES)]

        line = Text(no_wrap=True)
        for index in range(5):
            if index < lit:
                line.append("●", style=f"bold {NEON_RED}")
            else:
                line.append("○", style=TRACK_EDGE)
        line.append("  ")
        line.append_text(self.text)
        return line


class Activity:
    """Animated line showing what is happening right now.

    ┃   ●●●○○  memuat CUTTING 2 · 1/15

    It disappears when stopped, so only the permanent lines remain.
    """

    def __init__(self, markup="", gutter=True):

        self._prefix = f"{GUTTER}   " if gutter else "  "
        self._lights = _StartLights()

        # Keep the activity on one line: long labels are cut with "…"
        # instead of wrapping, which would leave stray lines behind.
        grid = Table.grid()
        grid.add_column(no_wrap=True, width=4 if gutter else 2)
        grid.add_column(no_wrap=True, overflow="ellipsis")
        grid.add_row(Text.from_markup(self._prefix), self._lights)

        self._live = Live(
            grid,
            console=console,
            transient=True,
            refresh_per_second=12.5,
        )

        self.update(markup)

    def update(self, markup):
        text = Text.from_markup(markup)
        text.no_wrap = True
        text.truncate(max(10, console.width - 13), overflow="ellipsis")
        self._lights.text = text

    def __enter__(self):
        self._live.start()
        return self

    def __exit__(self, *exc):
        self._live.stop()


# ============================================================
# RESULT
# ============================================================

def no_data():
    fail("Tidak ada data yang terkumpul")
    console.print("     [dim]· tanggal mungkin belum ada record[/dim]")
    console.print("     [dim]· struktur halaman mungkin berubah[/dim]")
    console.print("     [dim]· koneksi timeout / halaman gagal dimuat[/dim]")


def saved(filename, rows):
    size_kb = os.path.getsize(filename) / 1024

    ok("File tersimpan")
    console.print()
    field("file", f"[bold white]{escape(os.path.basename(filename))}[/bold white]")
    field("baris", f"[bold white]{rows}[/bold white]")
    field("ukuran", f"{size_kb:.1f} KB")
    field("folder", f"[dim]{escape(os.path.dirname(filename))}[/dim]")


def crashed(error):
    fail("Terjadi kesalahan", str(error))

    if "chromedriver" in str(error).lower() or "session not created" in str(error).lower():
        console.print(
            "     [yellow]→[/yellow] versi driver mungkin tidak cocok, jalankan "
            "[bold cyan]just update-driver[/bold cyan]"
        )

    console.print()
    console.print_exception(max_frames=4)


def finish_plain(started_at, success=True):
    """Closing line for tools that don't leave a browser open."""

    duration = format_duration(time.monotonic() - started_at)

    console.print()

    if success:
        console.print(
            f"[bold white]▚▚▚[/bold white] [bold green]Selesai[/bold green] "
            f"[dim]·[/dim] [cyan]{duration}[/cyan]"
        )
    else:
        console.print(
            f"[red]⚑[/red] [bold red]Gagal[/bold red] "
            f"[dim]·[/dim] [cyan]{duration}[/cyan]"
        )

    console.print()


def finish(started_at, success):
    duration = format_duration(time.monotonic() - started_at)

    console.print()

    if success:
        kerb()
        console.print()
        console.print(
            f"[bold white]▚▚▚[/bold white] [bold green]CHEQUERED FLAG[/bold green] "
            f"[dim]·[/dim] [cyan]{duration}[/cyan] "
            "[dim]· browser dibiarkan terbuka untuk dicek manual[/dim]"
        )
    else:
        console.print(
            f"[yellow]⚑[/yellow] [bold yellow]Selesai dengan masalah[/bold yellow] "
            f"[dim]·[/dim] [cyan]{duration}[/cyan] [dim]· cek pesan di atas[/dim]"
        )

    console.print()
