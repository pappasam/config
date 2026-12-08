# /// script
# dependencies = ["pynvim>=0.6"]
# ///
"""Exercise table cursor placement and compare editing with an ordinary Vim buffer.

Run with `uv run scripts/test_markdown_table_navigation.py`.
Requires the same Neovim/parsers as test_markdown_tables.py.
"""

import os
import tempfile
import time
from pathlib import Path

import pynvim

CONFIG = Path(__file__).resolve().parents[1] / "dotfiles/.config/nvim"
SOURCE = [
    "Before",
    "",
    "| Name | Description |",
    "| --- | --- |",
    "| first | alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa quebec romeo |",
    "| second | next cell |",
    "",
    "After",
]


def editor():
    nvim = pynvim.attach(
        "child",
        argv=["nvim", "--embed", "--headless", "-u", "NONE", "-i", "NONE", "-n"],
    )
    nvim.ui_attach(70, 28, rgb=True, ext_linegrid=True, ext_messages=True)
    return nvim


def settle(nvim):
    time.sleep(0.04)
    nvim.command("redraw!")


def keys(nvim, text):
    nvim.input(text)
    settle(nvim)


def cursor_screen(nvim):
    return nvim.exec_lua("""
        local w = vim.fn.getwininfo(vim.api.nvim_get_current_win())[1]
        local row = w.winrow + vim.fn.winline() - 1
        local col = w.wincol + vim.fn.wincol() - 1
        return {row, col, vim.fn.screenstring(row, col)}
    """)


def cursor_frames(nvim):
    """Read cursor positions actually flushed to the UI, including brief frames."""
    nvim.exec_lua("vim.rpcnotify(..., 'cursor_frame_barrier')", nvim.channel_id)
    frames, cursor = [], None
    while True:
        message = nvim.next_message()
        if message.name == "cursor_frame_barrier":
            return frames
        if message.name == "redraw":
            for event in message.args:
                if event[0] == "grid_cursor_goto":
                    cursor = event[-1]
                elif event[0] == "flush" and cursor is not None:
                    frames.append(cursor)
                    cursor = None


def check_horizontal_frames(nvim):
    for action in ["l", "h"]:
        cursor_frames(nvim)
        keys(nvim, action)
        row, col, _ = cursor_screen(nvim)
        frames = cursor_frames(nvim)
        assert frames, "the movement must emit a cursor frame"
        assert all(frame == [1, row - 1, col - 1] for frame in frames), (
            action,
            frames,
            (row, col),
        )


def check(nvim, plain):
    nvim.exec_lua("vim.opt.rtp:prepend(...)", str(CONFIG))
    for instance in (nvim, plain):
        instance.current.buffer[:] = SOURCE
        instance.current.window.cursor = (5, 11)
    nvim.exec_lua(
        "vim.bo.filetype='markdown'; dofile(...)", str(CONFIG / "ftplugin/markdown.lua")
    )
    nvim.command("setlocal conceallevel=3 concealcursor=nvic wrap")
    settle(nvim)

    # Entering a table starts at its first text, independently of the source
    # column that native conceal-based movement would choose.
    for action in ["gj", "j"]:
        nvim.current.window.cursor = (2, 0)
        settle(nvim)
        keys(nvim, action)
        assert nvim.current.window.cursor == (3, SOURCE[2].index("Name"))
        assert cursor_screen(nvim)[2] == "N"
        keys(nvim, "j")
        assert nvim.current.window.cursor == (5, SOURCE[4].index("first"))
        assert cursor_screen(nvim)[2] == "f"
        keys(nvim, "j")
        assert nvim.current.window.cursor == (6, SOURCE[5].index("second"))
        keys(nvim, "k")
        assert nvim.current.window.cursor == (5, SOURCE[4].index("first"))
    # Crossing a cell boundary snaps to its first visible text for native
    # motions and searches too; movement within that cell remains exact.
    keys(nvim, "e")
    assert cursor_screen(nvim)[2] == "t"
    keys(nvim, "w")
    assert nvim.current.window.cursor == (5, SOURCE[4].index("alpha"))
    keys(nvim, "w")
    assert nvim.current.window.cursor == (5, SOURCE[4].index("bravo"))
    keys(nvim, "b")
    assert nvim.current.window.cursor == (5, SOURCE[4].index("alpha"))
    keys(nvim, "b")
    assert nvim.current.window.cursor == (5, SOURCE[4].index("first"))
    keys(nvim, "/november\r")
    assert nvim.current.window.cursor == (5, SOURCE[4].index("alpha"))
    keys(nvim, "n")
    assert nvim.current.window.cursor == (5, SOURCE[4].index("november"))
    keys(nvim, "/cell\r")
    assert nvim.current.window.cursor == (6, SOURCE[5].index("next"))
    keys(nvim, "n")
    assert nvim.current.window.cursor == (6, SOURCE[5].index("cell"))
    nvim.current.window.cursor = (1, 0)
    settle(nvim)
    keys(nvim, "/november\r")
    assert nvim.current.window.cursor == (3, SOURCE[2].index("Name"))
    keys(nvim, "n")
    assert nvim.current.window.cursor == (5, SOURCE[4].index("alpha"))
    keys(nvim, "n")
    assert nvim.current.window.cursor == (5, SOURCE[4].index("november"))

    nvim.current.window.cursor = (5, 10)
    settle(nvim)
    keys(nvim, "l")
    start = cursor_screen(nvim)
    assert start[2] == "l", start
    check_horizontal_frames(nvim)
    keys(nvim, "j")
    down = cursor_screen(nvim)
    assert nvim.current.window.cursor[0] == 5, (
        "j must enter a continuation of this cell"
    )
    assert down[:2] == [start[0] + 1, start[1]], (start, down)
    check_horizontal_frames(nvim)
    keys(nvim, "k")
    assert nvim.current.window.cursor == (5, 11)
    assert cursor_screen(nvim) == start
    keys(nvim, "2gj")
    assert cursor_screen(nvim)[0] == start[0] + 2
    keys(nvim, "g0")
    assert cursor_screen(nvim)[2] == "q"
    keys(nvim, "g$")
    assert cursor_screen(nvim)[2] == "o"
    keys(nvim, "j")
    assert nvim.current.window.cursor[0] == 6
    keys(nvim, "k")
    assert nvim.current.window.cursor[0] == 5

    # Source-based motions and operators must have exactly native semantics.
    for instance in (nvim, plain):
        instance.current.window.cursor = (5, 10)
    for action in [
        "w",
        "e",
        "b",
        "l",
        "h",
        "fa",
        ";",
        "dw",
        "u",
        "\x12",
        "ciwCHANGED\x1b",
        "w",
        ".",
        "u",
        "u",
        "vey",
        "w",
        "p",
        "u",
        "qa~lq",
        "@a",
    ]:
        keys(nvim, action)
        keys(plain, action)
        assert nvim.current.buffer[:] == plain.current.buffer[:], action
        assert nvim.current.window.cursor == plain.current.window.cursor, action
        assert nvim.funcs.getreg('"') == plain.funcs.getreg('"'), action
        assert nvim.funcs.mode() == plain.funcs.mode(), action
        row, col = nvim.current.window.cursor
        char = nvim.current.buffer[row - 1].encode()[col:].decode()[0]
        if char.isalnum():
            assert cursor_screen(nvim)[2] == char, (action, cursor_screen(nvim), char)

    # A wrapped display motion must also work as an operator-pending motion.
    for instance in (nvim, plain):
        instance.current.buffer[:] = SOURCE
        instance.current.window.cursor = (5, 10)
    keys(nvim, "gj")
    target = nvim.current.window.cursor
    nvim.current.window.cursor = (5, 10)
    settle(nvim)
    keys(nvim, "dgj")
    assert nvim.funcs.mode() == "n"
    expected = SOURCE[4][:10] + SOURCE[4][target[1] :]
    assert nvim.current.buffer[4] == expected, (nvim.current.buffer[4], expected)

    nvim.current.buffer[:] = SOURCE
    nvim.current.window.cursor = (5, 10)
    settle(nvim)
    keys(nvim, "v2gj")
    assert nvim.funcs.mode() == "v"
    selected_position = nvim.current.window.cursor
    keys(nvim, "y")
    assert nvim.funcs.getreg('"') == SOURCE[4][10 : selected_position[1] + 1]

    # g$ is inclusive for operators and honors a display-line count.
    nvim.current.buffer[:] = SOURCE
    nvim.current.window.cursor = (5, 10)
    settle(nvim)
    keys(nvim, "2g$")
    end = nvim.current.window.cursor[1]
    nvim.current.window.cursor = (5, 10)
    settle(nvim)
    keys(nvim, "d2g$")
    assert nvim.current.buffer[4] == SOURCE[4][:10] + SOURCE[4][end + 1 :]
    nvim.current.buffer[:] = SOURCE
    settle(nvim)

    # The real cursor follows search matches on continuation lines.
    keys(nvim, "/november\r")
    assert cursor_screen(nvim)[2] == "n"
    assert nvim.current.window.cursor == (5, SOURCE[4].index("november"))
    keys(nvim, "iX")
    assert cursor_screen(nvim)[2] == "n", "insert cursor must follow inserted text"
    keys(nvim, "\x1b")
    assert cursor_screen(nvim)[2] == "X"

    # Mouse entry follows the same rule: table start, then cell start. Once
    # inside that cell, a click can target its exact continuation-line text.
    nvim.command("set mouse=a mousetime=0")
    nvim.current.buffer[:] = SOURCE
    nvim.current.window.cursor = (5, SOURCE[4].index("november"))
    settle(nvim)
    click = cursor_screen(nvim)
    nvim.current.window.cursor = (1, 0)
    settle(nvim)
    for expected in [
        (3, SOURCE[2].index("Name")),
        (5, SOURCE[4].index("alpha")),
        (5, SOURCE[4].index("november")),
    ]:
        nvim.api.input_mouse("left", "press", "", 0, click[0] - 1, click[1] - 1)
        settle(nvim)
        assert nvim.current.window.cursor == expected, (
            nvim.current.window.cursor,
            expected,
        )
        nvim.api.input_mouse("left", "release", "", 0, click[0] - 1, click[1] - 1)
        settle(nvim)
    assert cursor_screen(nvim) == click

    # Insert-mode arrows traverse the rendered lines without leaving Insert mode.
    nvim.current.buffer[:] = SOURCE
    nvim.current.window.cursor = (5, 10)
    keys(nvim, "i")
    start = cursor_screen(nvim)
    keys(nvim, "<Down>")
    assert nvim.funcs.mode() == "i"
    assert cursor_screen(nvim)[:2] == [start[0] + 1, start[1]]
    keys(nvim, "<Up>")
    assert cursor_screen(nvim) == start
    keys(nvim, "\x1b")

    # A movement immediately after an edit must use the new layout even before
    # the normal TextChanged event runs (as happens in macros and dot repeat).
    outcomes = []
    for combined in [False, True]:
        nvim.current.buffer[:] = SOURCE
        nvim.current.window.cursor = (5, 10)
        settle(nvim)
        if combined:
            keys(nvim, "iPREFIX \x1bj")
        else:
            keys(nvim, "iPREFIX \x1b")
            keys(nvim, "j")
        outcomes.append((nvim.current.window.cursor, cursor_screen(nvim)))
    assert outcomes[0] == outcomes[1]

    # Unicode bytes, wide glyphs, combining characters and concealed markup.
    nvim.current.buffer[:] = [
        "Before",
        "",
        "| A | B |",
        "| - | - |",
        "| 世界 café café | **bold** and [label](https://example.com) |",
        "",
        "After",
    ]
    for text in ["世", "界", "é", "é", "bold", "label"]:
        column = nvim.current.buffer[4].encode().index(text.encode())
        nvim.current.window.cursor = (5, column)
        settle(nvim)
        assert cursor_screen(nvim)[2] == (text if text == "é" else text[0]), (
            text,
            cursor_screen(nvim),
        )

    # The source line may be taller than the window. Traversal must keep the
    # real cursor visible and retain the intended column while scrolling.
    nvim.current.buffer[:] = [
        "Before",
        "",
        "| A | B |",
        "| - | - |",
        "| x | " + "alpha bravo charlie delta " * 45 + " |",
        "",
        "After",
    ]
    nvim.ui_try_resize(45, 12)
    nvim.current.window.cursor = (5, 6)
    settle(nvim)
    for action in ["j"] * 20 + ["k"] * 20:
        keys(nvim, action)
        row, col, char = cursor_screen(nvim)
        source_row, source_col = nvim.current.window.cursor
        assert source_row == 5
        assert 1 <= row <= nvim.current.window.height, (action, row, col, char)
        expected = nvim.current.buffer[4][source_col]
        assert char == expected, (action, row, col, char, expected)
    assert nvim.current.window.cursor == (5, 6)
    nvim.ui_try_resize(70, 28)

    # Empty cells and tables without optional outer pipes still have accurate
    # source positions; a rendered border must not steal the first character.
    nvim.current.buffer[:] = [
        "Before",
        "",
        "A | B",
        "- | -",
        "alpha | bravo",
        "| | empty first cell |",
        "",
        "After",
    ]
    nvim.current.window.cursor = (5, 0)
    settle(nvim)
    assert cursor_screen(nvim)[2] == "a"
    nvim.current.window.cursor = (6, 0)
    settle(nvim)
    keys(nvim, "iX\x1b")
    assert nvim.current.buffer[5].split("|")[1].strip() == "X", nvim.current.buffer[5]
    assert cursor_screen(nvim)[2] == "X"

    # Project the visual selection over virtual continuation lines too.
    nvim.current.buffer[:] = SOURCE
    nvim.current.window.cursor = (5, 10)
    nvim.command("highlight Visual guibg=#123456 guifg=#ffffff")
    nvim.command("set nohlsearch")
    settle(nvim)
    first = cursor_screen(nvim)
    original_attr = nvim.funcs.screenattr(first[0], first[1])
    keys(nvim, "v2gj")
    last = cursor_screen(nvim)
    selected_attr = nvim.funcs.screenattr(first[0], first[1])
    assert selected_attr != original_attr
    assert nvim.funcs.screenattr(last[0], last[1]) == selected_attr
    assert nvim.funcs.screenattr(last[0], last[1] + 1) != selected_attr
    keys(nvim, "\x1b")
    assert nvim.funcs.screenattr(first[0], first[1]) == original_attr

    # Native search highlighting must survive the rendered overlay.
    nvim.command("set hlsearch")
    keys(nvim, "/november\r")
    match = cursor_screen(nvim)
    assert nvim.funcs.screenattr(match[0], match[1]) != original_attr
    assert nvim.funcs.screenattr(match[0], match[1] - 1) == original_attr

    # Dragging selects source text, even when both endpoints are virtual lines.
    nvim.command("set mouse=a mousetime=0")
    nvim.api.input_mouse("left", "press", "", 0, match[0] - 1, match[1] - 1)
    settle(nvim)
    nvim.api.input_mouse("left", "drag", "", 0, match[0] - 1, match[1] + 2)
    settle(nvim)
    assert nvim.funcs.mode() == "v"
    keys(nvim, "y")
    assert nvim.funcs.getreg('"') == "nove"

    # Normal source splits share edits but keep an independent, raw view.
    nvim.command("vsplit")
    nvim.command("setlocal conceallevel=0 concealcursor=")
    nvim.current.window.cursor = (5, 10)
    keys(nvim, "iRAW\x1b")
    nvim.command("wincmd p")
    settle(nvim)
    assert nvim.current.buffer[4].startswith("| first | RAWalpha")
    nvim.current.window.cursor = (5, 10)
    settle(nvim)
    assert cursor_screen(nvim)[2] == "R"
    nvim.command("only")

    # Disabling rendering restores an ordinary buffer without changing its text.
    before = nvim.current.buffer[:]
    nvim.command("setlocal conceallevel=0")
    settle(nvim)
    assert nvim.current.buffer[:] == before
    nvim.current.window.cursor = (1, 0)
    keys(nvim, "j")
    assert nvim.current.window.cursor == (2, 0)
    errors = nvim.command_output("messages")
    assert "Error" not in errors and "stack traceback" not in errors, errors


def check_append(nvim):
    nvim.command("setlocal conceallevel=3 concealcursor=nvic")

    def position(column):
        # Enter the table, then the cell, then position within that cell.
        for _ in range(3):
            nvim.current.window.cursor = (5, column)
            settle(nvim)
            if nvim.current.window.cursor == (5, column):
                return
        raise AssertionError((column, nvim.current.window.cursor))

    def fixture(source, column):
        nvim.current.buffer[:] = [
            "Before",
            "",
            "| A | B |",
            "| - | - |",
            source,
            "",
            "After",
        ]
        settle(nvim)
        position(column)

    for source, column, end in [
        ("| first | second |", 2, 7),
        (SOURCE[4], 10, SOURCE[4].rindex(" |")),
        ("|first|second|", 1, 6),
        ("| | second |", 1, 1),
        ("| 世界 | second |", 2, 8),
        ("| **bold** | second |", 4, 10),
        ("first | second", 8, 14),
        ("first | " + "long text " * 80 + "end", 8, 811),
    ]:
        fixture(source, column)
        cursor_frames(nvim)
        keys(nvim, "A")
        assert nvim.funcs.mode() == "i"
        assert nvim.current.window.cursor == (5, end), (
            source,
            nvim.current.window.cursor,
            end,
        )
        assert nvim.current.buffer[4] == source
        row, col, char = cursor_screen(nvim)
        assert char == " ", (source, row, col, char)
        frames = cursor_frames(nvim)
        assert all(frame == [1, row - 1, col - 1] for frame in frames), frames
        keys(nvim, "X\x1b")
        raw = source.encode()
        once = (raw[:end] + b"X" + raw[end:]).decode()
        twice = (raw[:end] + b"XX" + raw[end:]).decode()
        assert nvim.current.buffer[4] == once
        position(column)
        keys(nvim, ".")
        assert nvim.current.buffer[4] == twice
        keys(nvim, "u")
        assert nvim.current.buffer[4] == once
        keys(nvim, "u")
        assert nvim.current.buffer[4] == source
        keys(nvim, "\x12")
        assert nvim.current.buffer[4] == once

    fixture("| first | second |", 2)
    keys(nvim, "3AX\x1b")
    assert nvim.current.buffer[4] == "| firstXXX | second |"
    fixture("| first | second |", 2)
    keys(nvim, "qaAX\x1bq")
    keys(nvim, "@a")
    assert nvim.current.buffer[4] == "| firstXX | second |"

    # An A used as a find target is not an append command.
    fixture("| has A letter | second |", 2)
    keys(nvim, "fAiX\x1b")
    assert nvim.current.buffer[4] == "| has XA letter | second |"

    # Outside rendered cells, A keeps its native line-end behavior.
    nvim.current.window.cursor = (1, 0)
    settle(nvim)
    keys(nvim, "AX\x1b")
    assert nvim.current.buffer[0] == "BeforeX"
    nvim.command("setlocal conceallevel=0")
    settle(nvim)
    nvim.current.window.cursor = (5, 2)
    keys(nvim, "AX\x1b")
    assert nvim.current.buffer[4] == "| has XA letter | second |X"


def check_trailing_spaces(nvim):
    nvim.command("setlocal conceallevel=3 concealcursor=nvic")
    source = (
        "| TDS eNPS went from -14 to +19 (27 people). | "
        "Slide 9 (eNPS by Department), slide 17 (Bright spots), slide 37 "
        "(TDS deep dive). 2025 TDS = DevOps and Engineering + Data Science "
        "and Product. |"
    )
    nvim.current.buffer[:] = [
        "Before",
        "",
        "| Claim | Reasoning |",
        "| --- | --- |",
        source,
        "",
        "After",
    ]
    settle(nvim)
    for _ in range(3):
        nvim.current.window.cursor = (5, 2)
        settle(nvim)
    keys(nvim, "A")
    start = cursor_screen(nvim)
    end = source.index(" |")
    for action, inserted in [
        (" ", " "),
        (" ", "  "),
        ("<BS>", " "),
        (" ", "  "),
        ("tail", "  tail"),
    ]:
        cursor_frames(nvim)
        keys(nvim, action)
        assert nvim.current.buffer[4] == source[:end] + inserted + source[end:]
        assert nvim.current.window.cursor == (5, end + len(inserted))
        row, col, char = cursor_screen(nvim)
        assert [row, col, char] == [start[0], start[1] + len(inserted), " "]
        assert all(frame == [1, row - 1, col - 1] for frame in cursor_frames(nvim))
    keys(nvim, "\x1b")
    keys(nvim, "u")
    assert nvim.current.buffer[4] == source

    # Spaces themselves may wrap. They must remain inside this cell, rather
    # than being dropped by the word-wrap algorithm or mapped to its border.
    keys(nvim, "A")
    start = cursor_screen(nvim)
    border = start[1]
    while nvim.funcs.screenstring(start[0], border) != "│":
        border += 1
        assert border <= 70
    spaces = " " * (border - start[1])
    keys(nvim, spaces)
    assert nvim.current.buffer[4] == source[:end] + spaces + source[end:]
    assert nvim.current.window.cursor == (5, end + len(spaces))
    assert cursor_screen(nvim) == [start[0] + 1, 4, " "]
    keys(nvim, "<BS>")
    assert cursor_screen(nvim) == [start[0], border - 1, " "]
    keys(nvim, "\x1b")
    # Leaving Insert mode still shows the actual trailing-space cursor.
    assert cursor_screen(nvim) == [start[0], border - 2, " "]

    # Ordinary a must work too, including insertion immediately before a pipe.
    unpadded = source[:end] + source[end + 1 :]
    nvim.current.buffer[4] = unpadded
    settle(nvim)
    for _ in range(3):
        nvim.current.window.cursor = (5, end - 1)
        settle(nvim)
    keys(nvim, "a")
    start = cursor_screen(nvim)
    keys(nvim, " ")
    assert nvim.current.buffer[4] == source
    assert nvim.current.window.cursor == (5, end + 1)
    assert cursor_screen(nvim) == [start[0], start[1] + 1, " "]
    keys(nvim, "<BS>")
    assert nvim.current.buffer[4] == unpadded
    assert cursor_screen(nvim) == start
    keys(nvim, "\x1b")


def check_counted_rows(nvim):
    nvim.command("setlocal conceallevel=3 concealcursor=nvic")
    source = [
        "Before",
        "",
        "| Claim | Reasoning |",
        "| --- | --- |",
        "| "
        + "Long claim with wrapped text. " * 4
        + "End??? | Right first "
        + "reasoning " * 15
        + "|",
        "| The next claim is shorter. | Right second explanation. |",
        "| Third claim. | Right third explanation. |",
        "",
        "After prose",
        "Another ordinary line",
        "Last ordinary line",
    ]
    nvim.current.buffer[:] = source
    settle(nvim)

    def position(row, column):
        for _ in range(3):
            nvim.current.window.cursor = (row, column)
            settle(nvim)
            if nvim.current.window.cursor == (row, column):
                return
        raise AssertionError(nvim.current.window.cursor)

    position(5, source[4].index("End???") + 5)
    keys(nvim, "1j")
    assert nvim.current.window.cursor == (6, source[5].index("The next"))
    assert cursor_screen(nvim)[2] == "T"
    keys(nvim, "1k")
    assert nvim.current.window.cursor == (5, source[4].index("Long claim"))
    keys(nvim, "2j")
    assert nvim.current.window.cursor == (7, source[6].index("Third claim"))
    keys(nvim, "2k")
    assert nvim.current.window.cursor == (5, source[4].index("Long claim"))

    position(5, source[4].index("Right first") + 8)
    keys(nvim, "1j")
    assert nvim.current.window.cursor == (6, source[5].index("Right second"))
    keys(nvim, "1k")
    assert nvim.current.window.cursor == (5, source[4].index("Right first"))
    keys(nvim, "2j")
    assert nvim.current.window.cursor == (7, source[6].index("Right third"))
    keys(nvim, "2k")
    assert nvim.current.window.cursor == (5, source[4].index("Right first"))
    keys(nvim, "v1j")
    assert nvim.funcs.mode() == "v"
    assert nvim.current.window.cursor == (6, source[5].index("Right second"))
    keys(nvim, "\x1b")

    position(5, source[4].index("Long claim"))
    keys(nvim, "j")
    assert nvim.current.window.cursor[0] == 5, "uncounted j still follows wrapped lines"
    assert nvim.current.window.cursor[1] > source[4].index("Long claim")
    position(9, 2)
    keys(nvim, "2j")
    assert nvim.current.window.cursor == (11, 2), "prose keeps native counted motion"
    assert nvim.current.buffer[:] == source


def check_entry_from_below(nvim):
    nvim.command("setlocal conceallevel=3 concealcursor=nvic")
    bottom = "| **Bottom cell** " + "wrapped words " * 12 + "| Right bottom cell |"
    source = [
        "Before",
        "",
        "| Left heading | Right heading |",
        "| --- | --- |",
        "| First body cell | Right first cell |",
        bottom,
        "",
        "After",
    ]
    nvim.current.buffer[:] = source
    settle(nvim)
    for below, column in [("", 0), ("Prose immediately below the table", 12)]:
        nvim.current.buffer[6] = below
        settle(nvim)
        for action in ["gk", "k", "1k", "<Up>"]:
            nvim.current.window.cursor = (7, column)
            settle(nvim)
            cursor_frames(nvim)
            keys(nvim, action)
            assert nvim.current.window.cursor == (6, bottom.index("Bottom")), action
            row, col, char = cursor_screen(nvim)
            assert char == "B", action
            assert all(
                frame == [1, row - 1, col - 1] for frame in cursor_frames(nvim)
            ), action
        for action in ["2gk", "2k"]:
            nvim.current.window.cursor = (7, column)
            settle(nvim)
            keys(nvim, action)
            assert nvim.current.window.cursor == (5, source[4].index("First"))

    # Entry from above still starts at the first header cell.
    for action in ["gj", "j"]:
        nvim.current.window.cursor = (2, 0)
        settle(nvim)
        keys(nvim, action)
        assert nvim.current.window.cursor == (3, source[2].index("Left heading"))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="markdown-table-navigation-") as temp:
        os.environ["NVIM_LOG_FILE"] = str(Path(temp) / "nvim.log")
        instances = [editor(), editor()]
        try:
            check(*instances)
            check_append(instances[0])
            check_trailing_spaces(instances[0])
            check_counted_rows(instances[0])
            check_entry_from_below(instances[0])
            print("Markdown table navigation checks passed.")
        finally:
            for instance in instances:
                try:
                    instance.command("qa!")
                except EOFError:
                    pass
