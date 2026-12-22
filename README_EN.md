# LabToolbox 🧪

**Lab Toolbox** — A modular, extensible toolkit for biomedical lab data analysis, built from Ruinong Pan's research scripts (F-DLC antibacterial surfaces, bacterial adhesion, LIPSS characterization).

> **中文版 README**: [README.md](README.md) | **English**: [README_EN.md](README_EN.md)

## 📦 Modules

| Module | Function | Dependencies |
|---|---|---|
| `growth_curve` | Bacterial growth curve fitting & OD/CFU analysis (E. coli, S. aureus) | numpy, scipy, matplotlib |
| `lipss_dloa` | LIPSS period / orientation-angle analysis from SEM images (DLOA) | numpy, scipy, opencv, matplotlib |
| `xdlvo` | XDLVO theory bacterial adhesion prediction (contact angle → SFE → ΔG) | numpy, scipy |
| `livedead` | LIVE/DEAD fluorescence statistics (viability %, two-way ANOVA) | pandas, statsmodels, openpyxl |
| `livedead_cellcounter` | LIVE/DEAD fluorescence image cell counting (repeat/time/area, summary + ANOVA) | numpy, opencv, Pillow |
| `livedead_visualizer` | **Counting big screen**: per-field scan animation (single-file HTML replay) + live mode (local server really processes each field and streams it) | numpy, scipy, tifffile, Pillow, (opencv for clump outlines) |
| `contact_angle` | Contact angle / surface free energy (OWRK) | numpy, scipy |
| `surfmetrics` | AFM/SEM height map → 3D + roughness (Sa/Sq/Sz) + surface area (Sdr) | numpy, scipy, tifffile, igor2* |
| `contact_schematic` | **AFM pipeline end step**: measured geometry (period / groove depth / pillar height) → 3D bacteria-on-texture schematic + contact-geometry figure | numpy, scipy, matplotlib, igor2* |
| `semtexture` | **Coupon-to-coupon consistency**: SEM period / orientation / coherence + tile-based ordered-area map + debris density + batch criteria (period CV, orientation SD, ICC) | numpy, scipy, pandas, matplotlib, Pillow |
| `naming` | **Naming assistant**: folder/file names → structured fields (species/repeat/time/condition/channel/field) preview; rules first, optional user-supplied API or local model (OpenAI-compatible) fallback | stdlib only (no new dependency) |
| `fumehood20` | **ASTRA-screened LIVE/DEAD workflow**: fume-hood 20 min — 5–100 px feature screen + >100 px frozen vision consensus (100–500 px artifact = 1) + manual review overrides + outlier-trimmed combined report | numpy, scipy, pandas, tifffile, opencv*, (python-docx/Word for DOCX/PDF) |

> *Install the maintained `igor2` reader for `.ibw` with `pip install -e ".[surf]"`.

> **Current source**: [Analysis contracts, units and migration](docs/analysis-contracts.md). Check with `python -m labtoolbox --version`.

📚 **Per-module implementation documentation** (algorithms, formulas, parameters, limitations, references — English + 中文): [docs/modules/README.md](docs/modules/README.md).

## 🖥️ GUI (tkinter, zero extra dependencies)

```
🧪 Lab Toolbox
┌──────────────────────────────────────────────────────┐
│ [📈 Growth Curve] [🔬 LIPSS/DLOA] [🧫 XDLVO] [🦠 LIVE/DEAD] [💧 Contact Angle] [🔬 Cell Count] [🏔️ Surface Morphology] │
│                                                      │
│  Each tab = one module's config panel                │
│  (pick file / fill params → click Run)               │
└──────────────────────────────────────────────────────┘
```

- **Bilingual UI**: toggle 中文 / English with the button in the top-right corner
- Launch: `python -m labtoolbox.gui`
- Results auto-save to the output directory, with a popup on completion

## 🚀 Quick Start

```bash
pip install -e .
# or with image-processing dependencies
pip install -e ".[image]"

# 🖥️ GUI (recommended)
python -m labtoolbox.gui

# Command line
labtoolbox --help
labtoolbox growth-curve --data data/growth_Ecoli.xlsx
labtoolbox lipss-dloa --folder data/sem_images/
labtoolbox xdlvo --angles '{"theta_diiodo":48.2,"theta_water":72.3,"theta_form":60.0}'
labtoolbox livedead --file data/livedead.xlsx
labtoolbox contact-angle --theta1 72.3 --theta2 48.2
labtoolbox surfmetrics --folder "AFM data dir" --output out   # batch: direct .ibw read
labtoolbox surfmetrics --file sample.ibw                     # single file
labtoolbox livedead-cellcounter examples/livedead_counter_demo --output out  # LIVE/DEAD image counting (ImageJ)
labtoolbox livedead-visualizer --repdir "repeat 1" --counts-csv livedead_raw_counts.csv --out out  # counting big screen (replay HTML)
labtoolbox livedead-visualizer --repdir "repeat 1" --live --pace 0.8         # counting big screen (live processing)
labtoolbox fumehood20 screen --dataset "fumehood-20min dataset" --out out/screen   # ASTRA 5–100 px screen
labtoolbox fumehood20 count --repdir "repeat 1" --features out/screen/fumehood20_small_object_features.csv --annotations annotations.csv --out out/count_r1
labtoolbox fumehood20 report --repeat1 out/count_r1 --repeat2 out/count_r2 --exclusions exclusions.csv --out out/report   # combined report
labtoolbox schematic --input "AFM data dir" --out out --label "515 nm"      # contact-geometry schematic (AFM end step)
```

## 📥 Downloads & installation

One desktop app per platform. The installer and the macOS DMGs **bundle ImageJ 1.54
and a private Java runtime**, so no Python / ImageJ / Java installation is required
and nothing is downloaded on first use.

| Platform | File | Notes |
|---|---|---|
| 🪟 Windows 10/11 (x64) | `LabToolbox-Setup-<version>.exe` | Installer (recommended): Chinese/English wizard, uninstaller |
| 🪟 Windows 10/11 (x64) | `LabToolbox-Windows-x64.zip` | Portable: unzip and run, no install |
| 🍎 macOS 11+ · Apple Silicon | `LabToolbox-macOS-AppleSilicon.dmg` | Native for M1/M2/M3/M4 |
| 🍎 macOS 11+ · Intel | `LabToolbox-macOS-Intel.dmg` | Native for Intel Macs |

> ⚠️ **These builds are unsigned** — no Windows code-signing certificate and no
> Apple Developer ID / notarization. On Windows, SmartScreen shows *"Windows
> protected your PC"* → **More info → Run anyway**. On macOS, first launch needs
> **Control-click → Open**, or run
> `xattr -dr com.apple.quarantine /Applications/LabToolbox.app`.
> Full steps, troubleshooting and how to add signing later:
> **[docs/INSTALL.md](docs/INSTALL.md)**.

Downloads: <https://github.com/DrFermion/LabToolbox/releases>

### Step-by-step installation (no command line needed)

No Python, no ImageJ, no Java to install: download one file, double-click, click Next. (A full Chinese walk-through with screenshots-style wording is in [README.md](README.md); more detail in [docs/INSTALL.md](docs/INSTALL.md).)

**Which file?** Open the releases page, expand **Assets** under the newest (**Latest**) release:

| Your computer | Download | Use it when |
|---|---|---|
| Windows 10/11 (64-bit) | `LabToolbox-Setup-<version>.exe` | Recommended installer (Start-menu entry, uninstaller) |
| Windows 10/11 (64-bit) | `LabToolbox-Windows-x64.zip` | Portable: unzip and run, no admin rights needed |
| Mac with Apple chip (M1/M2/M3/M4) | `LabToolbox-macOS-AppleSilicon.dmg` | Apple Silicon |
| Mac with Intel CPU | `LabToolbox-macOS-Intel.dmg` | Intel Macs |

Not sure which Mac you have? Apple menu → **About This Mac** → read the *Chip* line: "Apple M…" = Apple Silicon, "Intel" = Intel.

**Windows — installer (recommended, ~3 minutes)**

1. **Download** `LabToolbox-Setup-<version>.exe`. If the browser says the file may be harmful / isn't commonly downloaded, click **Keep**.
2. **Double-click** it. If the blue **"Windows protected your PC"** box appears, click **More info** → **Run anyway**. (The app is free and unsigned — no paid code-signing certificate — so Windows shows this for every unsigned program. It is not a virus.)
3. Click **Yes** on the "Do you want to allow this app to make changes to your device?" prompt.
4. If the small **Select Setup Language** window appears, choose your language → **OK**.
5. Click **Next** → keep the default folder `C:\Program Files\LabToolbox` → **Next** → optionally tick *Create a desktop shortcut* → **Next** → **Install** → wait 10–30 s → **Finish** (leave *Launch LabToolbox* ticked to open it right away).
6. **Check it works:** open **LabToolbox** from the Start menu. You should see the title "🧪 LabToolbox", ten tabs along the top and the green status line at the bottom. Click the **🔬 LIVE/DEAD cell counter** tab: the ImageJ line should show a path — that is the bundled ImageJ, ready to use.
7. **Uninstall:** Settings → Apps → Installed apps → **LabToolbox** → Uninstall.

**Windows — portable ZIP**

1. Download `LabToolbox-Windows-x64.zip`.
2. Right-click the zip → **Extract All…** (or 7-Zip → Extract). ⚠️ Extract **everything**: `LabToolbox.exe` needs the `_internal` folder next to it — do not drag the .exe out alone.
3. Open the extracted folder and double-click `LabToolbox.exe` (the first launch may take a few seconds while Windows scans it).
4. Nothing is installed; delete the folder to remove it.

**macOS**

1. Download the DMG that matches your chip.
2. Open the DMG and drag **LabToolbox** into **Applications**.
3. First launch: in Applications, **right-click (or Control-click) LabToolbox → Open → Open** again. No "Open" in the menu? System Settings → Privacy & Security → scroll to the bottom → **Open Anyway** → enter your password → Open. Or in Terminal: `xattr -dr com.apple.quarantine /Applications/LabToolbox.app`. (This is Gatekeeper on an unnotarized app, not a damaged download.)
4. Later launches work by double-click. Uninstall: drag LabToolbox from Applications to the Trash.

**Upgrading:** download the new installer and install it over the old version (settings and outputs are kept) — no need to uninstall first.

**Something went wrong?**

| Problem | Fix |
|---|---|
| "Windows protected your PC" | **More info** → **Run anyway** |
| Antivirus flags the installer | Add it to the trusted list and run again (unsigned personal builds are often heuristic false positives; you can upload the file to VirusTotal to double-check) |
| Nothing happens on double-click | Wait 10–30 s (first launch unpacks/scans); make sure it is 64-bit Windows 10/11; don't run from inside the zip — extract first |
| Portable build complains about missing files / imagej | Incomplete extraction — extract everything again so `_internal` sits next to `LabToolbox.exe` |
| Mac says "is damaged and can't be opened" | Not corrupted: right-click → Open, or the `xattr` command above |
| 32-bit Windows / very old OS | Not supported — requires 64-bit Windows 10/11 or macOS 11+ |

**Command-line users (optional):**

```bash
pip install -e .                  # core dependencies (Python 3.9+)
pip install -e ".[image]"         # extra image modules (opencv/Pillow)
python -m labtoolbox.gui          # GUI
labtoolbox --help                 # CLI
```

### Bundled ImageJ (nothing to install)

The LIVE/DEAD cell counter defaults to classic **ImageJ 1.54** (`Analyze Particles`).
The packaged app embeds `ij.jar`, a native **Eclipse Temurin 11 JRE** (x86_64 on
Intel, arm64 on Apple Silicon) and the read-only macro
`scripts/imagej/count_livedead.ijm` — so counting works offline and out of the box.
ImageJ 1.54 was verified to give identical counts on Java 11 and Java 8. Advanced
users can override the engine location with the `LABTOOLBOX_IMAGEJ_DIR`
environment variable. License/provenance: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## 🧩 Modular Design (built for extension)

```
labtoolbox/
├── common/          # Shared IO, fitting, statistics
├── growth_curve/    # Growth curves
├── lipss_dloa/      # LIPSS/DLOA
├── xdlvo/           # XDLVO
├── livedead/        # LIVE/DEAD
├── livedead_cellcounter/  # LIVE/DEAD fluorescence image counting
├── livedead_visualizer/   # LIVE/DEAD counting big screen (replay + live)
├── fumehood20/            # ASTRA 5–100 px screen + >100 px vision + manual overrides + combined report
├── contact_angle/   # Contact angle / SFE
├── i18n.py          # zh/en translations
├── gui.py           # tkinter GUI
└── cli.py           # Unified CLI (register new subcommands here)
```

**Adding a new module**: create a package under `labtoolbox/` (e.g. `raman/`), implement the `run(config) -> dict` interface, and register one line in `cli.py`. No changes needed to other modules.

## 🔬 Data Notes

- Raw data stays in OneDrive shared folders (not committed to the repo)
- `data/examples/` contains sanitized example data
- `examples/` holds the example tables opened by the GUI's "Open example table" buttons (growth curve / LIVE/DEAD)
- All modules accept Excel/CSV input; figures output to `output/`

## 🧠 Naming assistant (`naming`)

When input names do not follow one fixed convention, preview the parsed fields before counting:

```bash
labtoolbox naming <image_root>                  # rules only (offline, free, instant)
labtoolbox naming <image_root> --out plan.csv   # editable mapping table (species/repeat/time/condition/channel/field/confidence/source)
labtoolbox naming <image_root> --ai             # send only unresolved names to the configured OpenAI-compatible endpoint
labtoolbox livedead-cellcounter <image_root> --plan plan.csv  # count with the (hand-edited) mapping table
labtoolbox livedead-cellcounter <image_root> --use-ai         # naming assistant + counting in one step
```

- Two-stage parsing: deterministic rules first; only low-confidence rows (flagged `check`) are sent to the model when AI is enabled.
- The model only proposes names: only relative path names are sent (no images), output is a fixed JSON schema validated locally, and nothing is accepted silently.
- API settings (GUI `🧠 Naming` tab or `%APPDATA%\LabToolbox\ai.json`): `base_url` / `model` / `api_key` (DeepSeek, OpenAI, ...). Local models (Ollama / LM Studio / llama.cpp server) use the same interface, e.g. `http://localhost:11434/v1` with no key. Env vars `LABTOOLBOX_AI_BASE_URL / _MODEL / _API_KEY` override.

## 🛠️ Building from Source

```bash
pip install -e ".[build]"        # pyinstaller + igor2 (Bruker .ibw direct read)
python scripts/fetch_imagej.py   # ImageJ 1.54 + native Temurin 11 JRE -> vendor/imagej
pyinstaller labtoolbox.spec --noconfirm
python scripts/verify_bundle.py  # check dist contains imagej/ij.jar, JRE, macro, igor2
```

The macOS `Info.plist` version is taken from the git tag (`APP_VERSION`) or
`pyproject.toml` — it is not hardcoded. App icons are replaceable:
`assets/labtoolbox.ico` / `assets/labtoolbox.icns` (regenerate with
`python scripts/build_icons.py`).

Cross-platform builds are automated via GitHub Actions on every `v*` tag push
(and manual `workflow_dispatch` for build-only runs):

| Job | Runner | Output |
|---|---|---|
| Windows x64 | `windows-latest` | `LabToolbox-Setup-<version>.exe` + `LabToolbox-Windows-x64.zip` |
| macOS Intel | `macos-15-intel` | `LabToolbox-macOS-Intel.dmg` |
| macOS Apple Silicon | `macos-15` (arm64) | `LabToolbox-macOS-AppleSilicon.dmg` |

Builds are unsigned (no Authenticode, no Developer ID / notarization); see
[docs/INSTALL.md](docs/INSTALL.md) for the user-facing workarounds and how to add
signing to the workflow later.

## 📄 License

MIT (pending)

---

*Created by Ruinong Pan (DrFermion) — University of Dundee, Biomedical Engineering*
