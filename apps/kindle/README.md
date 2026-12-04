# MoonRoom for KOReader (Kindle)

Read MoonRoom's manga on a jailbroken Kindle running [KOReader](https://koreader.rocks), in
MoonRoom's look. Built for the Kindle 4 (600x800, 16 greys, no touch, five-way pad); it works on
any KOReader device with keys or a touch screen that can also be driven by keys.

MoonRoom does the heavy work: it finds the chapter on the manga sources, turns every page grey,
fits it to the Kindle's screen and sends the chapter as one CBZ
(`GET /manga/{id}/read/{source}/{chapter}/eink.cbz`). KOReader shows the pages. This add-on is the
part in between:

- **Sign in** with a code: the Kindle shows it, you approve it on your phone at `/link`
  (the same flow as the TV, but the session is not a TV session, so the TV PIN doesn't lock it).
- **Home**: continue reading, new chapters of what you follow, and your MyAnimeList reading list.
- **Title**: the chapters in ranges of 100, read marks, where you stopped, and Follow.
- **Search** across MoonRoom's catalog with KOReader's keyboard.
- **End of chapter**: saved to MoonRoom (and MyAnimeList), next chapter one press away.
- **Look**: Dark (default, like the site) or Paper, under the Menu key.
- Every page turn is saved a few seconds later. Offline, positions wait on the Kindle and are
  sent the next time Home opens.

The Kindle reaches MoonRoom through `/kindle/api/...` only (see `deploy/Caddyfile`), with a bearer
token. Nothing else of the API is exposed.

## Layout

```
moonroom.koplugin/       the add-on (copy to koreader/plugins/)
  main.lua               entry point: menu item, reader hooks (progress, end of chapter)
  moonroom/api.lua       HTTP, the session (refresh tokens are saved the moment they change)
  moonroom/store.lua     settings, downloaded chapters (the 30 latest are kept), offline queue
  moonroom/screens.lua   Home, Title, Search, End of chapter, Sign in, the Menu
  moonroom/ui.lua        shared pieces: focus outline, pills, covers, status and key bars
  moonroom/theme.lua     Dark and Paper palettes, fonts
  moonroom/reading.lua   download, open in KOReader, save progress
  moonroom/i18n.lua      English and Brazilian Portuguese (follows KOReader's language)
fonts/                   Instrument Serif and Manrope (SIL Open Font License), for koreader/fonts/
```

## Install

1. Jailbreak the Kindle and install KUAL and KOReader (the "kindle" package for a Kindle 4).
2. Plug the Kindle in. Copy `moonroom.koplugin` into `koreader/plugins/` and the `fonts` folder
   into `koreader/fonts/moonroom/`.
3. Eject, start KOReader, press **Menu** and open **Tools › MoonRoom**. The Kindle shows a code;
   open the site's `/link` page on your phone and enter it.
4. Optional: tick **Open MoonRoom when KOReader starts** in the same menu.

Without the fonts the add-on falls back to KOReader's Noto fonts.
