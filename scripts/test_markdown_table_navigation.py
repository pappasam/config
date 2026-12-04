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


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="markdown-table-navigation-") as temp:
        os.environ["NVIM_LOG_FILE"] = str(Path(temp) / "nvim.log")
        instances = [editor(), editor()]
        try:
            check(*instances)
            print("Markdown table navigation checks passed.")
        finally:
            for instance in instances:
                try:
                    instance.command("qa!")
                except EOFError:
                    pass
