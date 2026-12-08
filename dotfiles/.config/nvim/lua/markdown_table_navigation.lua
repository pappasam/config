local M = {}
local api = vim.api
local append_namespace
local append_request

local function state(win)
  return require("markdown_tables").state(win)
end

-- Every displayed character retains its byte position in the real Markdown.
-- All edits, operators, registers, search, undo, and repeat stay in that buffer.
local function locate(row, column)
  local best, distance
  for line, tokens in ipairs(row.lines) do
    for index, token in ipairs(tokens) do
      if token.col then
        local delta = math.abs(column - token.col)
        if token.finish and column >= token.col and column < token.finish then
          delta = 0
        end
        if not distance or delta < distance then
          best, distance = { line = line, index = index, token = token }, delta
        end
      end
    end
  end
  return best
end

local function first_text(row, cell)
  local empty
  for line, tokens in ipairs(row.lines) do
    for _, token in ipairs(tokens) do
      if token.col and token.cell and (not cell or token.cell == cell) then
        local point = { line = line, token = token }
        if token.finish and token.finish > token.col then
          return point
        end
        empty = empty or point
      end
    end
  end
  return empty
end

local function cell_at(row, column, previous)
  local point = locate(row, column)
  local pipe = row.source:sub(column + 1, column + 1) == "|"
  for _, range in ipairs(row.ranges) do
    if column >= range[1] and column < range[2] then
      pipe = false
      break
    end
  end
  if not pipe and point and point.token.cell then
    return point.token.cell
  end
  -- A source pipe is the boundary between cells. Crossing it counts as
  -- entering the neighboring cell, rather than stopping on decoration.
  if previous and previous.line == row.line and previous.cell then
    if column == previous.col then
      return previous.cell
    end
    local direction = column < previous.col and -1 or 1
    return math.max(1, math.min(#row.cells, previous.cell + direction))
  end
  for cell, range in ipairs(row.ranges) do
    if column <= range[2] then
      return cell
    end
  end
  return #row.cells
end

local function cell_end(row, cell)
  local range = row.ranges[cell]
  if range then
    local text = row.source:sub(range[1] + 1, range[2])
    return range[2] - #(text:match("%s*$") or "")
  end
end

function M.padding(win, line, range, source)
  if win ~= api.nvim_get_current_win() then
    return
  end
  local cursor = api.nvim_win_get_cursor(win)
  if cursor[1] - 1 ~= line then
    return
  end
  local text = source:sub(range[1] + 1, range[2])
  local first = range[2] - #(text:match("%s*$") or "")
  local last = cursor[2]
  if vim.fn.mode():sub(1, 1) ~= "i" then
    last = last + 1
  end
  if cursor[2] >= first and last > first and last <= range[2] then
    return { first = first, last = last }
  end
end

function M.padding_signature(s)
  local cursor = api.nvim_win_get_cursor(s.win)
  local row = s.rows and s.rows[cursor[1] - 1]
  if row then
    for cell, range in ipairs(row.ranges) do
      local padding = M.padding(s.win, row.line, range, row.source)
      if padding then
        return ("%d:%d:%d:%d"):format(
          row.line,
          cell,
          padding.first,
          padding.last
        )
      end
    end
  end
end

local function insertion_point(s, row, column)
  if not s.starting_append and vim.fn.mode():sub(1, 1) ~= "i" then
    return
  end
  local cell
  for index, range in ipairs(row.ranges) do
    if column >= cell_end(row, index) and column <= range[2] then
      cell = index
      break
    end
  end
  if not cell then
    return
  end
  for line = #row.lines, 1, -1 do
    local tokens = row.lines[line]
    for index = #tokens, 1, -1 do
      local token = tokens[index]
      if token.col and token.cell == cell then
        return { line = line, index = index, token = token }
      end
    end
  end
end

local function enter_cell(s, cursor, entry_row)
  if s.win ~= api.nvim_get_current_win() or vim.fn.mode():sub(1, 1) == "c" then
    return cursor
  end
  local previous = s.location
  local row = s.rows[cursor[1] - 1]
  local insertion = row and insertion_point(s, row, cursor[2])
  local cell = insertion and insertion.token.cell
    or (row and cell_at(row, cursor[2], previous))
  -- Edits retain Vim's resulting cursor position. Only navigation changes
  -- cell entry, including native word motions, searches, marks and clicks.
  if
    previous
    and previous.buf == s.buf
    and previous.tick == s.tick
    and (previous.line ~= cursor[1] - 1 or previous.col ~= cursor[2])
  then
    local delimiter = s.delimiters[cursor[1] - 1]
    if delimiter then
      local target = cursor[1] - 1 > previous.line and delimiter.after
        or delimiter.before
      row = s.rows[target]
      cell = 1
    end
    if row then
      if previous.table_start ~= row.table_start then
        -- Vertical movement chooses the row at the table edge it enters.
        -- Other navigation retains the default of starting at the header.
        row, cell = entry_row or s.rows[row.table_start], 1
      end
      if previous.line ~= row.line or previous.cell ~= cell then
        local first = first_text(row, cell)
        if first then
          cursor = { row.line + 1, first.token.col }
          api.nvim_win_set_cursor(s.win, cursor)
          s.goal = nil
        end
      end
    end
  end
  s.location = {
    buf = s.buf,
    tick = s.tick,
    line = cursor[1] - 1,
    col = cursor[2],
    cell = cell,
    table_start = row and row.table_start,
  }
  return cursor
end

local function selection(win)
  if win ~= api.nvim_get_current_win() then
    return
  end
  local mode = vim.fn.mode():sub(1, 1)
  if mode ~= "v" and mode ~= "V" and mode ~= "\22" then
    return
  end
  local anchor, cursor = vim.fn.getpos("v"), api.nvim_win_get_cursor(win)
  local first, last =
    { anchor[2] - 1, anchor[3] - 1 }, { cursor[1] - 1, cursor[2] }
  if first[1] > last[1] or (first[1] == last[1] and first[2] > last[2]) then
    first, last = last, first
  end
  return { first = first, last = last, mode = mode }
end

local function selected(row, token, visual)
  if not visual then
    return false
  end
  local first, last = visual.first, visual.last
  if row.line < first[1] or row.line > last[1] then
    return false
  end
  if visual.mode == "V" then
    return true
  end
  if not token.col then
    return false
  end
  if visual.mode == "\22" then
    local left = vim.fn.virtcol({ first[1] + 1, first[2] + 1 })
    local right = vim.fn.virtcol({ last[1] + 1, last[2] + 1 })
    local col = vim.fn.virtcol({ row.line + 1, token.col + 1 })
    return col >= math.min(left, right) and col <= math.max(left, right)
  end
  return (row.line > first[1] or token.col >= first[2])
    and (
      row.line < last[1]
      or token.col < last[2]
      or (token.col == last[2] and vim.o.selection ~= "exclusive")
    )
end

local function search_pattern()
  if not vim.o.hlsearch or vim.v.hlsearch == 0 then
    return ""
  end
  return vim.fn.getreg("/")
end

local function search_spans(source, pattern)
  local spans, offset = {}, 0
  if pattern == "" then
    return spans
  end
  local ignorecase = vim.o.ignorecase
    and not (vim.o.smartcase and pattern:find("%u"))
  pattern = (ignorecase and "\\c" or "\\C") .. pattern
  while offset <= #source do
    local ok, match = pcall(vim.fn.matchstrpos, source, pattern, offset)
    if not ok or match[2] < 0 then
      break
    end
    spans[#spans + 1] = { match[2], match[3] }
    offset = math.max(match[3], match[2] + 1)
  end
  return spans
end

local function stack(hl, extra)
  return type(hl) == "table" and vim.list_extend(vim.deepcopy(hl), { extra })
    or { hl, extra }
end

local function chunks(row, tokens, visual, first, last)
  local result = {}
  for i = first or 1, last or #tokens do
    local token = tokens[i]
    local hl = token.hl
    for _, span in ipairs(row.search or {}) do
      if token.col and token.col >= span[1] and token.col < span[2] then
        hl = stack(hl, "Search")
        break
      end
    end
    if selected(row, token, visual) then
      hl = stack(hl, "Visual")
    end
    result[#result + 1] = { token.text, hl }
  end
  return result
end

function M.draw(s, row)
  for _, id in ipairs(row.marks) do
    api.nvim_buf_del_extmark(s.buf, s.ns, id)
  end
  row.marks = {}
  row.search = search_spans(row.source, search_pattern())
  local function mark(column, options)
    options.priority = 200
    row.marks[#row.marks + 1] =
      api.nvim_buf_set_extmark(s.buf, s.ns, row.line, column, options)
  end
  local cursor = api.nvim_win_get_cursor(s.win)
  local active = s.win == api.nvim_get_current_win()
    and cursor[1] - 1 == row.line
  local point = active
      and (insertion_point(s, row, cursor[2]) or locate(row, cursor[2]))
    or nil
  row.active_line = point and point.line or 1
  local visual = selection(s.win)
  local above, below = {}, {}
  if row.top then
    above[#above + 1] = row.top
  end
  for i, tokens in ipairs(row.lines) do
    if i < row.active_line then
      above[#above + 1] = chunks(row, tokens, visual)
    elseif i > row.active_line then
      below[#below + 1] = chunks(row, tokens, visual)
    end
  end
  if row.bottom then
    below[#below + 1] = row.bottom
  end
  mark(0, {
    end_row = row.line,
    end_col = #row.source,
    conceal = "",
    end_right_gravity = true,
  })
  if #above > 0 then
    mark(0, { virt_lines = above, virt_lines_above = true })
  end
  if #below > 0 then
    mark(0, { virt_lines = below })
  end
  if point then
    -- Put the real cursor between two inline decorations. The source remains
    -- concealed, but the cursor now occupies its corresponding rendered glyph.
    -- Moving the preceding wraps above this buffer line makes vertical cursor
    -- positioning and scrolling native too; no simulated cursor or edit buffer.
    local tokens = row.lines[point.line]
    local prefix = chunks(row, tokens, visual, 1, point.index - 1)
    local suffix = chunks(row, tokens, visual, point.index)
    local column = math.min(cursor[2], #row.source)
    local char = vim.fn.strcharpart(row.source:sub(column + 1), 0, 1, true)
    if #prefix > 0 then
      mark(column, {
        virt_text = prefix,
        virt_text_pos = "inline",
        right_gravity = false,
        hl_mode = "replace",
      })
    end
    mark(column + #char, {
      virt_text = suffix,
      virt_text_pos = #char > 0 and "inline" or "overlay",
      hl_mode = "replace",
    })
  else
    mark(0, {
      virt_text = chunks(row, row.lines[1], visual),
      virt_text_pos = "overlay",
      hl_mode = "replace",
    })
  end
end

function M.refresh(s, entry_row)
  local cursor = enter_cell(s, api.nvim_win_get_cursor(s.win), entry_row)
  local visual = selection(s.win)
  local search = search_pattern()
  local signature = vim.inspect({
    cursor,
    visual,
    vim.fn.mode(),
    api.nvim_get_current_win(),
    search,
  })
  if signature == s.navigation_signature then
    return
  end
  for line, row in pairs(s.rows) do
    if
      line == cursor[1] - 1
      or line == s.cursor_line
      or visual
      or s.visual
      or s.search ~= search
    then
      M.draw(s, row)
    end
  end
  s.navigation_signature, s.cursor_line, s.visual, s.search =
    signature, cursor[1] - 1, visual, search
  if s.win == api.nvim_get_current_win() and s.rows[cursor[1] - 1] then
    local row = s.rows[cursor[1] - 1]
    local height = api.nvim_win_get_height(s.win)
    local margin = math.min(vim.wo[s.win].scrolloff, math.floor(height / 2))
    if vim.fn.winline() > height - margin then
      -- Neovim does not scroll when only the number of virtual lines above
      -- the cursor changes. Show the tail of those lines as top filler.
      local view = vim.fn.winsaveview()
      view.topline, view.skipcol = cursor[1], 0
      view.topfill = math.min(row.active_line - 1, height - margin - 1)
      vim.fn.winrestview(view)
    end
  end
end

local function nearest(tokens, x, cell)
  local best, distance
  for _, token in ipairs(tokens) do
    if token.col and token.cell == cell then
      local delta = math.abs(token.x - x)
      if not distance or delta < distance then
        best, distance = token, delta
      end
    end
  end
  return best
end

function M.move(direction, count, logical)
  -- A macro can edit and move before TextChanged/CursorMoved have fired.
  require("markdown_tables").refresh()
  local s = state()
  local cursor = api.nvim_win_get_cursor(0)
  local row = s and s.rows[cursor[1] - 1]
  local key = (logical and "" or "g") .. (direction < 0 and "k" or "j")
  if not row then
    -- Native screen motions see the concealed source row as having no text
    -- and land at its end. Resolve table entry explicitly instead.
    for step = 1, count do
      vim.cmd.normal({ key, bang = true })
      local destination = api.nvim_win_get_cursor(0)
      local entry = s and s.rows[destination[1] - 1]
      local first = entry and first_text(entry)
      if first then
        api.nvim_win_set_cursor(0, { entry.line + 1, first.token.col })
        s.goal = nil
        M.refresh(s, entry)
        if step < count then
          M.move(direction, count - step, logical)
        end
        return
      end
    end
    return
  end
  local point = locate(row, cursor[2])
  if not point then
    return
  end
  local goal = s.goal
  if not goal or goal.row ~= cursor[1] or goal.col ~= cursor[2] then
    goal = { x = point.token.x, cell = point.token.cell }
  end
  if logical then
    goal.cell = cell_at(row, cursor[2], s.location)
  end
  local line, target = point.line, point.token
  for step = 1, count do
    -- Counted j/k traverse table rows, preserving the cell's column rather
    -- than the source byte offset (which can land in a different cell).
    if logical then
      line = direction < 0 and 1 or #row.lines
    end
    repeat
      line = line + direction
      if line < 1 or line > #row.lines then
        local next_line = direction < 0 and row.previous or row.following
        local next_row = s.rows[next_line]
        if not next_row then
          local last = api.nvim_buf_line_count(s.buf) - 1
          next_line = math.max(0, math.min(last, next_line))
          local column = vim.fn.virtcol2col(s.win, next_line + 1, goal.x + 1)
          api.nvim_win_set_cursor(
            0,
            { next_line + 1, math.max(0, column - 1) }
          )
          s.goal = nil
          if step < count then
            vim.cmd.normal({
              (count - step) .. key,
              bang = true,
            })
          end
          return
        end
        row = next_row
        local first = first_text(row, goal.cell)
        if first then
          line, target = first.line, first.token
          goal.x, goal.cell = target.x, target.cell
          break
        end
        line = direction < 0 and #row.lines or 1
      end
      target = nearest(row.lines[line], goal.x, goal.cell)
    until target and (row.line ~= cursor[1] - 1 or target.col ~= cursor[2])
  end
  api.nvim_win_set_cursor(0, { row.line + 1, target.col })
  goal.row, goal.col = row.line + 1, target.col
  s.goal = goal
  M.refresh(s)
end

function M.boundary(last, count)
  require("markdown_tables").refresh()
  if last and count > 1 then
    M.move(1, count - 1)
  end
  local s = state()
  local cursor = api.nvim_win_get_cursor(0)
  local row = s and s.rows[cursor[1] - 1]
  local point = row and locate(row, cursor[2])
  if not point then
    vim.cmd.normal({ last and "g$" or "g0", bang = true })
    return
  end
  local target
  for _, token in ipairs(row.lines[point.line]) do
    if
      token.col
      and token.cell == point.token.cell
      and (not token.finish or token.finish > token.col)
    then
      target = token
      if not last then
        break
      end
    end
  end
  if target then
    api.nvim_win_set_cursor(0, { row.line + 1, target.col })
    s.goal = nil
    M.refresh(s)
  end
end

local function mouse_target()
  local mouse = vim.fn.getmousepos()
  local s = state(mouse.winid)
  if not s or not s.buf or not s.rows then
    return
  end
  local info = vim.fn.getwininfo(mouse.winid)[1]
  local x = mouse.wincol - info.textoff - 1
  for _, row in pairs(s.rows) do
    local position = vim.fn.screenpos(mouse.winid, row.line + 1, 1)
    if position.row > 0 then
      local first = position.row - row.active_line + 1
      local line = mouse.screenrow - first + 1
      if row.lines[line] then
        local best, distance
        for _, token in ipairs(row.lines[line]) do
          if token.col then
            local delta = math.abs(token.x - x)
            if not distance or delta < distance then
              best, distance = token, delta
            end
          end
        end
        if best then
          return { win = mouse.winid, row = row.line + 1, col = best.col }
        end
      end
    end
  end
end

function M.mouse(drag)
  local target = mouse_target()
  if not target then
    return
  end
  api.nvim_set_current_win(target.win)
  if drag and vim.fn.mode() == "n" then
    vim.cmd.normal({ "v", bang = true })
  end
  api.nvim_win_set_cursor(0, { target.row, target.col })
  local s = state()
  s.goal = nil
  M.refresh(s)
end

local function motion(key, direction, screen)
  return function()
    local s = state()
    local logical = not screen and vim.v.count > 0
    local row = api.nvim_win_get_cursor(0)[1] - 1
    if
      s
      and s.rows
      and next(s.rows)
      and (not logical or s.rows[row] or s.rows[row + direction])
    then
      return ("<Cmd>lua require('markdown_table_navigation').move(%d,%d,%s)<CR>"):format(
        direction,
        vim.v.count1,
        tostring(logical)
      )
    end
    return not screen and vim.v.count == 0 and "g" .. key or key
  end
end

function M.setup()
  if not append_namespace then
    append_namespace = api.nvim_create_namespace("markdown_table_append")
    -- Observe the native command, including its replay by '.' and macros.
    -- Replacing A with cursor movement + i would lose native append repeat.
    vim.on_key(function(key)
      append_request = nil
      if key == "A" and vim.fn.mode(1) == "n" then
        require("markdown_tables").refresh()
        local s = state()
        local cursor = api.nvim_win_get_cursor(0)
        if s and s.buf and s.rows[cursor[1] - 1] then
          local row = s.rows[cursor[1] - 1]
          local cell = cell_at(row, cursor[2], s.location)
          append_request = {
            win = s.win,
            buf = s.buf,
            line = row.line,
            column = cell_end(row, cell),
          }
        end
      end
    end, append_namespace)
    local group =
      api.nvim_create_augroup("MarkdownTableAppend", { clear = true })
    api.nvim_create_autocmd("InsertEnter", {
      group = group,
      callback = function()
        local request = append_request
        append_request = nil
        if
          not request
          or not request.column
          or request.win ~= api.nvim_get_current_win()
          or request.buf ~= api.nvim_get_current_buf()
        then
          return
        end
        local s = state()
        -- Native A already allows a cursor past the last byte. Avoid resetting
        -- that position while InsertEnter still reports Normal mode.
        if api.nvim_win_get_cursor(0)[2] ~= request.column then
          api.nvim_win_set_cursor(0, { request.line + 1, request.column })
        end
        -- InsertEnter restores the cursor unless v:char is nonempty.
        vim.v.char = "A"
        s.starting_append = true
        M.refresh(s)
        s.starting_append = nil
      end,
    })
  end
  if vim.b.markdown_table_navigation then
    return
  end
  vim.b.markdown_table_navigation = true
  for key, direction in pairs({ j = 1, k = -1 }) do
    vim.keymap.set(
      { "n", "x" },
      key,
      motion(key, direction, false),
      { buffer = true, expr = true, desc = "Move through wrapped table cells" }
    )
    vim.keymap.set(
      { "n", "x", "o" },
      "g" .. key,
      motion("g" .. key, direction, true),
      {
        buffer = true,
        expr = true,
        desc = "Move through a displayed table line",
      }
    )
  end
  for key, direction in pairs({ ["<Down>"] = 1, ["<Up>"] = -1 }) do
    vim.keymap.set({ "n", "x", "i" }, key, motion(key, direction, true), {
      buffer = true,
      expr = true,
      desc = "Move through wrapped table cells",
    })
  end
  for _, key in ipairs({ "g0", "g^", "g$" }) do
    vim.keymap.set({ "n", "x", "o" }, key, function()
      local s = state()
      if s and s.rows[api.nvim_win_get_cursor(0)[1] - 1] then
        local inclusive = key == "g$" and vim.fn.mode(1):sub(1, 2) == "no"
        return (inclusive and "v" or "")
          .. "<Cmd>lua require('markdown_table_navigation').boundary("
          .. tostring(key == "g$")
          .. ","
          .. vim.v.count1
          .. ")<CR>"
      end
      return key
    end, {
      buffer = true,
      expr = true,
      desc = "Move to the edge of a wrapped cell line",
    })
  end
  for key, drag in pairs({ ["<LeftMouse>"] = false, ["<LeftDrag>"] = true }) do
    vim.keymap.set(
      { "n", "x", "i" },
      key,
      function()
        if mouse_target() then
          return "<Cmd>lua require('markdown_table_navigation').mouse("
            .. tostring(drag)
            .. ")<CR>"
        end
        return key
      end,
      { buffer = true, expr = true, desc = "Locate text in a rendered table" }
    )
  end
end

return M
