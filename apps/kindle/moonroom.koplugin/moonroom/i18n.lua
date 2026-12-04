--[[--
The add-on's words, in English and Brazilian Portuguese, picked by KOReader's own language
setting. Kept apart from KOReader's gettext catalog, which only knows KOReader's strings.
--]]

local strings = {
    en = {
        meta_description = "Read MoonRoom manga: continue reading, new chapters and search, sized for e-ink.",
        menu_open = "MoonRoom",
        menu_open_at_start = "Open MoonRoom when KOReader starts",
        hello_morning = "Good morning, %1",
        hello_afternoon = "Good afternoon, %1",
        hello_evening = "Good evening, %1",
        continue_reading = "Continue reading",
        chapter_page = "Chapter %1 · page %2 of %3",
        chapter_n = "Chapter %1",
        chapter_one_shot = "One-shot",
        new_chapters = "New chapters",
        new = "New",
        today = "today",
        yesterday = "yesterday",
        days_ago = "%1 days ago",
        following = "Following",
        nothing_yet = "Nothing to continue yet",
        nothing_yet_body = "Search for a manga to start reading.",
        hint_move = "move",
        hint_open = "open",
        hint_menu = "search · settings",
        hint_range = "range",
        hint_chapter = "chapter",
        hint_read = "read",
        hint_back_home = "home",
        hint_type = "type",
        hint_result = "result",
        hint_next_chapter = "next chapter",
        hint_back_list = "chapter list",
        key_menu = "Menu",
        key_back = "Back",
        key_keyboard = "Keyboard",
        chapters_count = "%1 chapters",
        chapters = "Chapters",
        reading_in = "Reading in %1 · %2",
        continue_chapter = "Continue · ch. %1",
        start_reading = "Read chapter %1",
        follow_yes = "✓ Following",
        follow_no = "Follow",
        page_n = "page %1",
        no_chapters = "No source has chapters of this title right now.",
        search = "Search",
        search_hint = "Title of a manga",
        results = "%1 results",
        no_results = "Nothing found. Try another spelling.",
        end_of_chapter = "End of chapter",
        saved = "Saved",
        saved_mal = "Saved · MyAnimeList updated to %1",
        saved_offline = "Saved on the Kindle · sent when online",
        next_press = "Next · press ● to start",
        pages_n = "%1 pages",
        last_chapter = "You're up to date",
        last_chapter_body = "That was the last chapter out. MoonRoom will list the next one under New chapters.",
        chapter_list = "Chapter list",
        home = "Home",
        sign_in_title = "Sign in to MoonRoom",
        sign_in_body = "On your phone, open %1 and enter this code:",
        sign_in_wait = "Waiting for your phone…",
        sign_in_expired = "The code expired. Press ● for a new one.",
        sign_in_declined = "The sign-in was declined.",
        signed_in = "Signed in. Hi, %1.",
        loading = "Loading…",
        downloading = "Getting chapter %1…",
        offline = "The Kindle is offline. Turn Wi-Fi on and try again.",
        server_error = "MoonRoom didn't answer. Try again in a moment.",
        source_error = "This chapter couldn't be fetched right now. Try again, or pick another chapter.",
        settings = "Settings",
        theme = "Look",
        theme_dark = "Dark",
        theme_paper = "Paper",
        server = "Server address",
        sign_out = "Sign out",
        sign_out_confirm = "Sign this Kindle out of MoonRoom? Downloaded chapters stay.",
        refresh = "Refresh",
        close = "Close",
        status_battery = "%1%",
        lang_en = "English",
        ["lang_pt-br"] = "Portuguese",
        lang_es = "Spanish",
    },
    pt = {
        meta_description = "Leia os mangás do MoonRoom: continuar lendo, capítulos novos e busca, no tamanho do e-ink.",
        menu_open = "MoonRoom",
        menu_open_at_start = "Abrir o MoonRoom quando o KOReader iniciar",
        hello_morning = "Bom dia, %1",
        hello_afternoon = "Boa tarde, %1",
        hello_evening = "Boa noite, %1",
        continue_reading = "Continuar lendo",
        chapter_page = "Capítulo %1 · página %2 de %3",
        chapter_n = "Capítulo %1",
        chapter_one_shot = "One-shot",
        new_chapters = "Capítulos novos",
        new = "Novo",
        today = "hoje",
        yesterday = "ontem",
        days_ago = "há %1 dias",
        following = "Seguindo",
        nothing_yet = "Nada para continuar ainda",
        nothing_yet_body = "Busque um mangá para começar a ler.",
        hint_move = "mover",
        hint_open = "abrir",
        hint_menu = "buscar · configurações",
        hint_range = "faixa",
        hint_chapter = "capítulo",
        hint_read = "ler",
        hint_back_home = "início",
        hint_type = "digitar",
        hint_result = "resultado",
        hint_next_chapter = "próximo capítulo",
        hint_back_list = "lista de capítulos",
        key_menu = "Menu",
        key_back = "Voltar",
        key_keyboard = "Teclado",
        chapters_count = "%1 capítulos",
        chapters = "Capítulos",
        reading_in = "Lendo em %1 · %2",
        continue_chapter = "Continuar · cap. %1",
        start_reading = "Ler capítulo %1",
        follow_yes = "✓ Seguindo",
        follow_no = "Seguir",
        page_n = "página %1",
        no_chapters = "Nenhuma fonte tem capítulos deste título agora.",
        search = "Buscar",
        search_hint = "Título de um mangá",
        results = "%1 resultados",
        no_results = "Nada encontrado. Tente outra grafia.",
        end_of_chapter = "Fim do capítulo",
        saved = "Salvo",
        saved_mal = "Salvo · MyAnimeList atualizado para %1",
        saved_offline = "Salvo no Kindle · enviado quando estiver online",
        next_press = "Próximo · aperte ● para começar",
        pages_n = "%1 páginas",
        last_chapter = "Você está em dia",
        last_chapter_body = "Esse foi o último capítulo lançado. O MoonRoom mostra o próximo em Capítulos novos.",
        chapter_list = "Lista de capítulos",
        home = "Início",
        sign_in_title = "Entrar no MoonRoom",
        sign_in_body = "No celular, abra %1 e digite este código:",
        sign_in_wait = "Esperando o celular…",
        sign_in_expired = "O código expirou. Aperte ● para um novo.",
        sign_in_declined = "A entrada foi recusada.",
        signed_in = "Conectado. Olá, %1.",
        loading = "Carregando…",
        downloading = "Baixando o capítulo %1…",
        offline = "O Kindle está offline. Ligue o Wi-Fi e tente de novo.",
        server_error = "O MoonRoom não respondeu. Tente de novo daqui a pouco.",
        source_error = "Não deu para buscar este capítulo agora. Tente de novo ou escolha outro capítulo.",
        settings = "Configurações",
        theme = "Visual",
        theme_dark = "Escuro",
        theme_paper = "Papel",
        server = "Endereço do servidor",
        sign_out = "Sair",
        sign_out_confirm = "Desconectar este Kindle do MoonRoom? Os capítulos baixados ficam.",
        refresh = "Atualizar",
        close = "Fechar",
        status_battery = "%1%",
        lang_en = "inglês",
        ["lang_pt-br"] = "português",
        lang_es = "espanhol",
    },
}

local I18n = {}

--- "pt" when KOReader runs in Portuguese, else "en".
function I18n.lang()
    local ok, setting = pcall(function()
        return G_reader_settings and G_reader_settings:readSetting("language")
    end)
    local code = (ok and setting) or os.getenv("LANGUAGE") or os.getenv("LANG") or "en"
    return code:sub(1, 2):lower() == "pt" and "pt" or "en"
end

--- The string for `key`, with %1, %2... replaced by the extra arguments.
function I18n.t(key, ...)
    local table_ = strings[I18n.lang()]
    local text = table_[key] or strings.en[key] or key
    local args = { ... }
    return (text:gsub("%%(%d)", function(n)
        local value = args[tonumber(n)]
        return value ~= nil and tostring(value) or ""
    end))
end

--- A language code in words ("pt-br" -> "Portuguese"), or the code itself.
function I18n.language_name(code)
    local key = "lang_" .. tostring(code or "")
    local found = strings[I18n.lang()][key] or strings.en[key]
    return found or tostring(code or "")
end

I18n._strings = strings
return I18n
