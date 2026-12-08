" Commands {{{

command! P packupdate

command! GG call s:gitsigns_toggle()
function! s:gitsigns_toggle()
  Gitsigns toggle_deleted
  Gitsigns toggle_linehl
endfunction

command! Color call s:color()
function! s:color()
  set lazyredraw
  try
    only
    cd ~/.local/share/nvim/site/pack/core/opt/papercolor-theme-slim
    edit ./colors/PaperColorSlim.vim
    setlocal cursorlineopt=both cursorbind scrollbind
    vsplit
    edit ./colors/PaperColorSlimLight.vim
    setlocal cursorlineopt=both cursorbind scrollbind
    wincmd h
    normal! M
    ColorSync
  finally
    set nolazyredraw
  endtry
endfunction

command! ColorSync call s:color_sync()
function! s:color_sync() " 'scrollbind' does not work with colorizer
  let current_win = winnr()
  execute 'windo ' .. line('.')
  windo normal! z.
  redraw
  execute current_win .. 'wincmd w'
  ColorizerReloadAllBuffers
endfunction

command! Fit call s:resize_window_width()
function! s:resize_window_width()
  set lazyredraw
  try
    let max_length = max(map(range(1, line('$')), "virtcol([v:val, '$'])"))
    let leading_space = getwininfo(win_getid())[0].textoff
    normal! ma
    execute ':vertical resize ' .. (max_length + leading_space)
    normal! `a
  finally
    set nolazyredraw
  endtry
endfunction

command! CleanUnicode call s:clean_unicode()
function! s:clean_unicode()
  set lazyredraw
  try
    let save = winsaveview()
    silent! %substitute/”/"/g
    silent! %substitute/“/"/g
    silent! %substitute/’/'/g
    silent! %substitute/‘/'/g
    silent! %substitute/—/ - /g
    silent! %substitute/…/.../g
    silent! %substitute/​//g
    silent! %substitute/–/-/g
    silent! %substitute/‐/-/g
    silent! %substitute/ / /g
    silent! %substitute/　/ /g
    silent! %substitute/′/'/g
    silent! %substitute/″/"/g
    silent! %substitute/•/*/g
    silent! %substitute/·/*/g
    silent! %substitute/°/^/g
    silent! %substitute/™/(tm)/g
    silent! %substitute/©/(c)/g
    silent! %substitute/®/(r)/g
    silent! %substitute/×/x/g
    silent! %substitute/÷/\//g
    silent! %substitute/±/+\/-/g
    silent! %substitute/½/1\/2/g
    silent! %substitute/¼/1\/4/g
    silent! %substitute/¾/3\/4/g
    silent! %substitute/‽/?!/g
    silent! %substitute/¿/?/g
    silent! %substitute/¡/!/g
    call winrestview(save)
  finally
    set nolazyredraw
  endtry
endfunction

command! EditNvimConfig call s:edit_nvim_config()
function! s:edit_nvim_config()
  set lazyredraw
  try
    cd ~/config/dotfiles/.config/nvim
    edit  ~/config/dotfiles/.config/nvim/init.vim
    tabe ~/config/dotfiles/.config/nvim/lua/packages.lua
    1tabnext
  finally
    set nolazyredraw
  endtry
endfunction

command! EditShell call s:edit_shell()
function! s:edit_shell()
  set lazyredraw
  try
    cd ~
    edit ~/.config/shell/common.sh
    tabe ~/.zshrc
    1tabnext
  finally
    set nolazyredraw
  endtry
endfunction

command! ResizeTabs call s:resize_tabs()
function! s:resize_tabs()
  set lazyredraw
  try
    let current_tab = tabpagenr()
    tabdo wincmd =
    execute 'tabnext ' .. current_tab
  finally
    set nolazyredraw
  endtry
endfunction

command! TrimWhitespace call s:trim_whitespace()
function! s:trim_whitespace()
  set lazyredraw
  try
    let save = winsaveview()
    if &filetype ==? 'markdown' " Only trailing, 1 trailing, and 2+ trailing
      silent!              %substitute/^\s\+$//e
      silent! %global/\S\s$/substitute/\s$//g
      silent!              %substitute/\s\s\s\+$/  /e
    else
      silent! %substitute/\s\+$//e
    endif
    call winrestview(save)
  finally
    set nolazyredraw
  endtry
endfunction

command! -range C <line1>,<line2>call s:copy_reference(<range>)
function! s:copy_reference(range_type) range
  if &filetype == 'NvimTree'
    normal gy
    return
  endif
  let file_path = expand('%:p')
  if file_path == ''
    echohl WarningMsg | echo 'No file to copy' | echohl None
    return
  endif
  if a:range_type == 0
    let reference = file_path
  elseif a:firstline == a:lastline
    let reference = file_path .. ':' .. a:firstline
  else
    let reference = file_path .. ':' .. a:firstline .. '-' .. a:lastline
  endif
  call setreg('+', reference)
  echo 'Copied: ' .. reference
endfunction

command! -range CD <line1>,<line2>call s:copy_diagnostics_reference(<range>)
function! s:copy_diagnostics_reference(range_type) range
  let file_path = expand('%:p')
  if file_path == ''
    echohl WarningMsg | echo 'No file to copy' | echohl None
    return
  endif
  if a:range_type == 0
    let reference = file_path
    let firstline = 1
    let lastline = line('$')
  elseif a:firstline == a:lastline
    let reference = file_path .. ':' .. a:firstline
    let firstline = a:firstline
    let lastline = a:lastline
  else
    let reference = file_path .. ':' .. a:firstline .. '-' .. a:lastline
    let firstline = a:firstline
    let lastline = a:lastline
  endif

  let diagnostics = luaeval('require("diagnostic_reference").lines(_A.firstline, _A.lastline)', {'firstline': firstline, 'lastline': lastline})
  if empty(diagnostics)
    echo 'No diagnostics found'
    return
  endif
  let output = reference
  let output ..= "\n" .. join(diagnostics, "\n")
  call setreg('+', output)
  echo 'Copied Diagnostics: ' .. reference
endfunction

command! Focus call s:focuswriting()
function! s:focuswriting()
  set lazyredraw
  try
    let original_cursor = getcurpos()
    let current_buffer = bufnr('%')
    let original_window = win_getid()
    let focus_origin = get(w:, 'focuswriting_origin', original_window)
    tabe
    " Left Window
    let w:focuswriting_padding = bufnr('%')
    setlocal buftype=nofile bufhidden=wipe noswapfile nomodifiable readonly nobuflisted nonumber norelativenumber fillchars=eob:\  colorcolumn=0 winhighlight=Normal:NormalFloat
    vsplit
    vsplit
    " Right Window
    let w:focuswriting_padding = bufnr('%')
    setlocal nomodifiable readonly nobuflisted nonumber norelativenumber fillchars=eob:\  colorcolumn=0 winhighlight=Normal:NormalFloat
    wincmd h
    " Middle Window
    let w:focuswriting = 1
    vertical resize 88
    execute 'buffer ' .. current_buffer
    setlocal number norelativenumber wrap winfixwidth colorcolumn=0 nofoldenable conceallevel=3 concealcursor=nvic
    wincmd =
    call setpos('.', original_cursor)
    normal! zz0
    let w:focuswriting_origin = focus_origin
    call nvim_win_set_var(original_window, 'focuswriting_origin', focus_origin)
  finally
    set nolazyredraw
  endtry
endfunction

function! s:focuswriting_sync()
  " Native scrollbind only works within a tab; carry the view across tabs.
  if !exists('w:focuswriting_origin')
    return
  endif
  let view = winsaveview()
  for window in getwininfo()
    if window.winid != win_getid() && window.bufnr == bufnr('%')
          \ && get(window.variables, 'focuswriting_origin', 0) == w:focuswriting_origin
      call win_execute(window.winid, 'call winrestview(' .. string(view) .. ')')
    endif
  endfor
endfunction

command! CustomQuitPre call s:custom_quit_pre()
function! s:custom_quit_pre()
  " Close only padding windows before quitting the writing window.
  if !exists('w:focuswriting')
    return
  endif
  for window in gettabinfo(tabpagenr())[0].windows
    if getwinvar(window, 'focuswriting_padding', -1) == winbufnr(window)
      call nvim_win_close(window, v:false)
    endif
  endfor
endfunction

command! CopySelection call s:copy_selection()
function! s:copy_selection()
  call setreg('+', getregion(getpos('v'), getpos('.'), #{type: mode()}), mode() . 'u')
endfunction

function! s:copy_clipboard(lines, regtype)
  " Preserve the existing behavior of trimming one trailing newline.
  let lines = copy(a:lines)
  if !empty(lines) && lines[-1] ==# ''
    call remove(lines, -1)
  endif
  call luaeval("require('vim.ui.clipboard.osc52').copy('+')(_A)", lines)
endfunction

" }}}
" Mappings {{{

let g:mapleader = ','
cnoremap <C-a> <Home>
cnoremap <C-e> <End>
cnoremap <C-b> <Left>
cnoremap <C-f> <Right>
cnoremap <C-d> <Del>
cnoremap <A-b> <S-Left>
cnoremap <A-f> <S-Right>
cnoremap <C-u> <C-E><C-U>
inoremap <C-a> <Home>
inoremap <C-e> <End>
inoremap <C-b> <Left>
inoremap <C-f> <Right>
inoremap <A-b> <C-Left>
inoremap <A-f> <C-Right>
" help ins-completion
inoremap <expr> <C-Y> pumvisible() && complete_info().selected == -1 ? "\<C-N>\<C-Y>" : "\<C-Y>"
nnoremap ' ,
nnoremap <expr> k v:count == 0 ? 'gk' : 'k'
xnoremap <expr> k v:count == 0 ? 'gk' : 'k'
nnoremap <expr> j v:count == 0 ? 'gj' : 'j'
xnoremap <expr> j v:count == 0 ? 'gj' : 'j'
nnoremap <expr> J v:count == 0 ? '<esc>' : 'J'
nnoremap <A-1> 1gt
nnoremap <A-2> 2gt
nnoremap <A-3> 3gt
nnoremap <A-4> 4gt
nnoremap <A-5> 5gt
nnoremap <A-6> 6gt
nnoremap <A-7> 7gt
nnoremap <A-8> 8gt
nnoremap <A-9> <Cmd>tablast<CR>
nnoremap <Leader>ek <Cmd>edit ~/config/dotfiles/.config/kitty/kitty.conf<CR>
nnoremap <Leader>em <Cmd>edit ~/config/dotfiles/.config/mise/config.toml<CR>
nnoremap <Leader>ep <Cmd>edit ~/config/docs/samples/ai-prompts.md<CR>
nnoremap <Leader>ev <Cmd>EditNvimConfig<CR>
nnoremap <Leader>es <Cmd>EditShell<CR>
xnoremap <Leader>y "+y
nnoremap <Leader>y "+y
vnoremap <LeftRelease> <Cmd>CopySelection<CR>
vnoremap <2-LeftRelease> <Cmd>CopySelection<CR>
vnoremap <3-LeftRelease> <Cmd>CopySelection<CR>
nnoremap <expr> za line('.') == 1 ? 'za' : 'kjza'
" help lsp-defaults
nnoremap <Leader>d <Cmd>lua vim.diagnostic.enable(not vim.diagnostic.is_enabled())<CR>
nnoremap <C-k> <Cmd>lua vim.lsp.buf.hover({max_width=79})<CR>
nnoremap K K
nnoremap grd <Cmd>lua vim.diagnostic.open_float()<CR>
nnoremap grD <Cmd>lua vim.diagnostic.setqflist()<CR>
nnoremap <C-h> <Cmd>lua vim.lsp.buf.document_highlight()<CR>
" help vim.snippet
snoremap <C-l> <Cmd>lua vim.snippet.stop()<CR><Esc>
nnoremap <Leader>s <Cmd>lua vim.snippet.stop()<CR>
" https://github.com/machakann/vim-sandwich
nmap s <Nop>
xmap s <Nop>
" https://github.com/stevearc/aerial.nvim
nnoremap <Space>l <Cmd>AerialToggle<CR>
" https://github.com/nvim-tree/nvim-tree.lua
nnoremap <Space>j <Cmd>NvimTreeToggle<CR>
nnoremap <Space>f <Cmd>NvimTreeFindFileToggle<CR>
" https://github.com/pappasam/nvim-repl
nnoremap <Space>r <Cmd>ReplToggle<CR>
nmap <silent> <Leader>r <Plug>(ReplSendLine)
xmap <silent> <Leader>r <Plug>(ReplSendVisual)
nmap <silent> <Leader>c <Plug>(ReplSendCell)
" https://github.com/lewis6991/gitsigns.nvim
nnoremap <Leader>gg <Cmd>Gitsigns toggle_word_diff<CR>
nnoremap <Leader>g= <Cmd>Gitsigns preview_hunk_inline<CR>
nnoremap <Leader>gh <Cmd>Gitsigns preview_hunk<CR>
nnoremap <Leader>gu <Cmd>Gitsigns reset_hunk<CR>
" https://github.com/nvim-telescope/telescope.nvim
nnoremap <C-t><C-b> <Cmd>Telescope buffers<CR>
nnoremap <C-t><C-d> <Cmd>Telescope diagnostics<CR>
nnoremap <C-t><C-f> <Cmd>Telescope live_grep<CR>
nnoremap <C-t><C-g> <Cmd>Telescope git_status<CR>
nnoremap <C-t><C-h> <Cmd>Telescope help_tags<CR>
nnoremap <C-t><C-o> <Cmd>Telescope oldfiles<CR>
nnoremap <C-t><C-t> <Cmd>Telescope find_files hidden=true<CR>
nnoremap <C-t><C-w> <Cmd>Telescope grep_string<CR>
nnoremap z= <Cmd>Telescope spell_suggest<CR>
" https://github.com/pappasam/vim-filetype-formatter
nnoremap <Leader>f <Cmd>FiletypeFormat<CR>
xnoremap <Leader>f :FiletypeFormat<CR>
nnoremap <Leader>gd <Cmd>DiffReview<CR>
nnoremap <Leader>gD <Cmd>DiffReviewClose<CR>

" }}}
" Autocmds {{{

augroup init_custom
  autocmd!
  autocmd BufRead,BufNewFile *.mdx set filetype=markdown
  autocmd BufRead,BufNewFile *.murmure set filetype=json
  autocmd BufRead,BufNewFile */.github/workflows/*.yml,*/.github/workflows/*.yaml set filetype=yaml.ghactions
  autocmd BufRead,BufNewFile *.min.js set filetype=none
  autocmd BufRead,BufNewFile *.{1p,1pm,2pm,3pm,4pm,5pm} set filetype=nroff
  autocmd BufRead,BufNewFile *.log set filetype=log
  autocmd BufWritePre * TrimWhitespace
  autocmd TextYankPost,TextPutPost * silent! lua vim.hl.hl_op({higroup="VisualNOS", timeout=250})
  autocmd QuitPre * CustomQuitPre
  autocmd WinLeave * call s:focuswriting_sync()
  autocmd VimResized * ResizeTabs
augroup end

" }}}
" Settings {{{

" https://github.com/pappasam/vim-filetype-formatter
let g:vim_filetype_formatter_ft_maps = {'yaml.ghactions': 'yaml'}
lua vim.loader.enable(true) -- speed up lua load times (experimental)
if &background == 'dark'
  colorscheme PaperColorSlim
else
  colorscheme PaperColorSlimLight
endif
set termguicolors
lua require("settings")
lua require("lsp")
lua require("treesitter")
lua require("packages")
lua require("snippets").setup()
aunmenu PopUp.-2-
aunmenu PopUp.How-to\ disable\ mouse
digraph '' 699  " Hawaiian character ʻ
set breakat=\ \	,])/-
set breakindent
set breakindentopt=list:-1
set complete=F,o,.,w,b,u
set completeopt=menuone,noselect,fuzzy,nosort,popup
set cursorline
set cursorlineopt=number
set diffopt+=algorithm:histogram,inline:word,indent-heuristic
set expandtab
set exrc
set foldcolumn=auto
set foldmethod=marker
set foldnestmax=1
set grepprg=rg\ --vimgrep
set guicursor=n-v-sm:block-Cursor,i-ci-c-ve:ver25-Cursor,r-cr-o:hor20-Cursor
set ignorecase
set isfname+=@-@,:
set linebreak
set mouse=a
set noshowcmd
set noshowmode
set noswapfile
set notimeout
set number
set path+=/usr/include/x86_64-linux-gnu/
set pumborder=single
set pummaxwidth=60
set shiftwidth=2
set shortmess+=c
set showtabline=2
set signcolumn=yes
set smartcase
set smoothscroll
set softtabstop=2
set spelllang=en_us
set splitright
set updatetime=300
set wildmode=longest:full
set winborder=single
let $PATH = $PWD .. '/node_modules/.bin:' .. $PATH
if $XDG_SESSION_TYPE ==# 'wayland' && executable('wl-paste')
  let g:clipboard = {
        \ 'name': 'OSC 52 copy / wl-paste',
        \ 'copy': {
        \   '+': function('s:copy_clipboard'),
        \   '*': function('s:copy_clipboard'),
        \ },
        \ 'paste': {
        \   '+': ['wl-paste', '--no-newline'],
        \   '*': ['wl-paste', '--no-newline'],
        \ },
        \ 'cache_enabled': 0,
        \ }
elseif executable('xsel')
  let g:clipboard = {
        \ 'name': 'OSC 52 copy / xsel paste',
        \ 'copy': {
        \   '+': function('s:copy_clipboard'),
        \   '*': function('s:copy_clipboard'),
        \ },
        \ 'paste': {
        \   '+': ['xsel', '--clipboard', '--output'],
        \   '*': ['xsel', '--clipboard', '--output'],
        \ },
        \ 'cache_enabled': 0,
        \ }
endif
let g:loaded_python3_provider = 0
let g:loaded_perl_provider = 0
let g:loaded_ruby_provider = 0
let g:loaded_node_provider = 0
let g:loaded_netrw = 1
let g:loaded_netrwPlugin = 1
let g:markdown_recommended_style = 0
let g:tex_flavor = 'latex'
let g:loaded_nvim_dir_plugin = 1

" }}}
