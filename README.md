# FPPL SiteCalc (v1.0 LOCKED)

Numpad-first, Apple-style bidirectional construction & currency calculator with auto-tagged scrolling tape.

## Files
- `calc_engine.py` — Unit, expression, currency FX, and inline tag parser (`LEN`, `AREA`, `VOL`, `CURR`, `NUM`).
- `site_calc.py` — Obsidian-dark UI with `Ctrl+Alt+C` global summon, dual-box live conversion, custom dark scrollbar, vector pin icon, and CSV export.
- `Start_SiteCalc.vbs` — Silent background launcher (`pythonw.exe`).
- `test_calc_engine.py` — Unit test suite (`9/9` passing).
- `site_calc.ico` / `site_calc.png` — App & taskbar icon.
- `site_calc_tape.json` — Persistent tape, tags, and saved window geometry.
- `currency_rates.json` — Cached live FX rates with offline fallback.

## Shortcuts
- `Ctrl+Alt+C` — Summon / focus from anywhere on Windows
- `F1` — Cycle tabs (`LEN` → `AREA` → `VOL` → `CURR` → `NUM`)
- `F2` — Swap From/To units
- `F4` — Toggle Always-on-Top pin
- `Tab` — Switch between `From` and `To` boxes
- `Enter` — Log calculation to scrolling tape (`@T1`, `@T2`, or inline `@gf1`)
- `Up` / `Down` — Navigate tape; `Insert` / `Ctrl+R` recalls selected tag
- `Esc` — Clear boxes (or hide window when empty)
