# FPPL SiteCalc — Construction & Currency Calculator

A fast, **numpad-first**, Apple-style bidirectional construction and currency calculator built for **Quantity Surveying, Site Engineering, and CAD/BIM workflows** on Windows.

Summon it from anywhere with **`Ctrl+Alt+C`**, convert lengths/areas/volumes/currencies live in either direction, log every calculation to an **auto-tagged scrolling tape**, and export your takeoff ledger to CSV.

---

## Key Features

- **Bidirectional Dual-Box Conversion (`From` ⇄ `To`):** Type math expressions (`+`, `-`, `*`, `/`, parentheses) in **either** the top (`From`) or bottom (`To`) box—the opposite box updates live.
- **Numpad-First & Feet-Inches Native:** Supports `12'6" + 4'3"`, `10ft + 1m`, `12' * 10' * 6"`, decimal feet, metric (`m`, `mm`, `cm`), `brass` (`100 cu.ft`), and bare-number multiplication.
- **5 Color-Coded Modes:**
  - `LEN` — Length (`ft`, `ft-in`, `m`, `mm`, `cm`, `in`, `yd`)
  - `AREA` — Area (`sq.ft`, `sq.m`, `sq.yd`, `acre`)
  - `VOL` — Volume (`cu.ft`, `cu.m`, `brass`, `L`)
  - `CURR` — Currency (`INR ₹`, `USD $`, `AED`, `EUR €`, `GBP £`, `SGD`, `SAR`, `JPY ¥`) with live FX fetch (`↻ FX`) and offline caching
  - `NUM` — Standard single-box calculator
- **Auto-Tagged & Inline-Tagged Scrolling Tape:**
  - Press `Enter` to log results with auto-tags (`@T1`, `@T2`, ...) and timestamps (`DD-Mon HH:MM`).
  - **Runtime tagging:** Type `12.5 + 4.2 @gf1` or `gf1 = 12.5 + 4.2` to name a tag on the fly.
  - **Double-click any `@tag`** to rename it inline.
  - **Reuse anywhere:** Click `Use` (or type `@gf1 + 2`) to recall a tagged value with its unit preserved.
  - **One-click Copy & Export:** `Copy` (with unit), `#` (raw number for Excel/Revit/AutoCAD), `^c`/`^v` per box, and **CSV Export**.
- **Instant Summon & Persistent Workspace:** Global `Ctrl+Alt+C` hotkey, custom always-on-top vector pin, dark scrollbar, and automatic saving of tape history + window size/position.

---

## Supported Units

| Category | Units |
| :--- | :--- |
| **Length (`LEN`)** | Feet (`ft`), Feet & Inches (`ft-in`), Meters (`m`), Millimeters (`mm`), Centimeters (`cm`), Inches (`in`), Yards (`yd`) |
| **Area (`AREA`)** | Square Feet (`sq.ft`), Square Meters (`sq.m`), Square Yards (`sq.yd`), Acres (`acre`) |
| **Volume (`VOL`)** | Cubic Feet (`cu.ft`), Cubic Meters (`cu.m`), Brass (`100 cu.ft`), Liters (`L`) |
| **Currency (`CURR`)** | `INR (₹)`, `USD ($)`, `AED`, `EUR (€)`, `GBP (£)`, `SGD`, `SAR`, `JPY (¥)` |
| **Numeric (`NUM`)** | Unitless arithmetic (`+`, `-`, `*`, `/`, `()`) |

---

## Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+Alt+C` | Summon / focus SiteCalc from any Windows app |
| `Enter` / `Numpad Enter` | Evaluate and log to scrolling tape |
| `Tab` | Switch focus between `From` and `To` boxes |
| `F1` | Cycle mode (`LEN` → `AREA` → `VOL` → `CURR` → `NUM`) |
| `F2` | Swap `From` and `To` units |
| `F3` | Toggle between `LEN` and `NUM` |
| `F4` | Toggle Always-on-Top pin |
| `Up` / `Down` | Navigate tape entries |
| `Insert` / `Ctrl+R` | Recall selected `@tag` into active box |
| `Ctrl+C` | Copy selected tape result (with unit) |
| `Esc` | Clear input boxes (or hide window when empty) |

---

## Quick Start (Windows)

### Prerequisites
- **Python 3.11+** (with `tkinter`, included in standard Windows Python installer)
- **Pillow (`PIL`)** & **`pynput`** (for icon generation and `Ctrl+Alt+C` global hotkey):
  ```powershell
  pip install pillow pynput
  ```

### Run
```powershell
git clone https://github.com/royisuser/Esential_Conv_Claculator.git
cd Esential_Conv_Claculator
python site_calc.py
```
Or launch silently in the background via `Start_SiteCalc.vbs`.

### Run Unit Tests
```powershell
python test_calc_engine.py -v
```

---

## Project Structure

```text
Esential_Conv_Claculator/
├── calc_engine.py        # Unit, dimensional math, currency FX & inline tag parser
├── site_calc.py          # Tkinter UI, global hotkey, dark scrollbar & CSV export
├── test_calc_engine.py   # Unit tests for conversions, math & tag parsing
├── Start_SiteCalc.vbs    # Silent Windows background launcher (pythonw.exe)
├── site_calc.ico         # Windows app & taskbar icon
├── site_calc.png         # PNG app icon
├── .gitignore            # Excludes local tape, cached FX rates & __pycache__
└── README.md             # Project documentation
```
