# <img src="NG-Extract.png" alt="NG Extract" width="64" height="64" align="middle"> Neo Geo ROM Extractor

**[v1.5.0](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/tag/v1.5.0) · One download per platform. No separate Python installation.**

The [first desktop UI](https://github.com/DrRetroMod/neogeo-rom-extractor/tree/v1.3.0) lets you rebuild MAME sets from [30 supported Neo Geo PC games](#currently-supported-games) you own, copy existing ZIPs and collect BIOS files. Choose your folders and follow each game’s progress in the sidebar.

[Get the app](#get-the-app) · [First scan](#first-scan) · [Copy existing ZIPs](#copy-existing-zips) · [BIOS](#collect-loose-bios-files) · [Build from source](#build-from-source) · [Command line](#command-line)

![The native macOS app with Crossed Swords selected in Your games](docs/screenshots/library.png)

The Windows and Linux app has light and dark themes. It follows your desktop’s setting, or you can choose one yourself.

| Light | Dark |
| --- | --- |
| ![The Windows and Linux app in the light theme, with six games ready to extract](docs/screenshots/desktop-light.png) | ![The same window in the dark theme](docs/screenshots/desktop-dark.png) |

*Screenshots use sample folders and placeholder files. The Windows and Linux previews were rendered offscreen. No games or BIOS files are included.*

## Get the app

| Platform | Download | How to open |
| --- | --- | --- |
| macOS 14+, Apple silicon | [macOS DMG](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/download/v1.5.0/Neo-Geo-Extractor-macOS-arm64.dmg) | Open the disk image, drag **Neo Geo Extractor** to **Applications** and eject the image. |
| Windows 10+, x64 | [Windows EXE](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/download/v1.5.0/Neo-Geo-Extractor-Windows-x64.exe) | Save the executable where you want to keep it and double-click it. |
| Linux desktop, x86-64 (glibc 2.35+) | [Linux AppImage](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/download/v1.5.0/Neo_Geo_ROM_Extractor-1.5.0-x86_64.AppImage) | In file properties, allow execution as a program, then open the AppImage. |

> **Windows and Linux still need manual testing.** Automated checks run on Windows and Ubuntu 22.04. Please [report any problems](https://github.com/DrRetroMod/neogeo-rom-extractor/issues) with your OS version and the steps to reproduce them.

Each download includes the runtime and game modules. No support files need to sit beside the app. Keep the app outside your Games folder.

- **macOS** may block the app because it is ad-hoc signed and has not been notarized by Apple.
- **Windows** may warn about the unsigned executable. It unpacks its runtime to a temporary folder on launch.
- **Linux** targets Ubuntu 22.04 and compatible distributions with glibc 2.35 or later. It needs a graphical session, OpenGL and Qt-compatible X11 or Wayland libraries. If FUSE is unavailable, run `./Neo_Geo_ROM_Extractor-1.5.0-x86_64.AppImage --appimage-extract-and-run` from its directory.

**Theme** · On Windows and Linux, the app follows your desktop’s light or dark setting. To choose one yourself, set **Theme** to **Light** or **Dark** on the setup screen or at the bottom of the game list. Desktops that don’t report a preference get the light theme.

**Updates** · The app checks GitHub for a new version when it opens. Nothing is downloaded until you choose **Update**. Each update must be signed with this project’s release key and match its signed checksum, or the app refuses to install it. Finish any extraction, then choose **Restart and update**. To turn the check off, use **Updates** below the game list on Windows and Linux, or the **Neo Geo Extractor** menu on macOS. v1.4.0 and earlier can’t update themselves, so download v1.5.0 yourself.

**Upgrading from v1.3.0?** Keep the previous folder until you’ve checked `project_files/backups/`, `project_files/failed/` and `project_files/logs/` for anything you want to keep. The new app puts these folders under **Save folder**. It leaves earlier backups in place.

[Release notes](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/tag/v1.5.0) · [SHA-256 checksums](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/download/v1.5.0/SHA256SUMS.txt)

## First scan

1. Choose **Games folder**. Select one installed game or the folder containing your collection. For ZIP-only collections, select the parent folder containing the individual game folders.
2. Choose **Save folder**. Pick a writable location outside your games folder.
3. The app scans automatically. Click **Scan** to refresh after adding games.

**Your games** shows titles with extractable files, an existing ROM ZIP or both. The counts can overlap.

| Scan result | What it means |
| --- | --- |
| Games to extract | The installation matches a supported game’s file requirements. |
| Existing ROM ZIPs | The Games folder contains ZIP filenames matching known MAME sets. |
| Already saved | The app found matching ZIP filenames in the Save folder under `extracted_neogeo_games/`. |
| ZIPs to copy | Archives qualify under the [top-level folder rule](#copy-existing-zips). The count can include BIOS and unrelated ZIPs. |

For ZIPs, the scan checks filenames only. Scanning never starts extraction or copying.

**The games folder stays read-only.** The app remembers both locations. If a drive is disconnected, it asks you to reconnect it or replace the missing folder.

<details>
<summary>See the first-launch folder choices</summary>

![The Games folder and Save folder choices on first launch](docs/screenshots/setup.png)

</details>

## Choose what to save

| If you want to… | Choose |
| --- | --- |
| Process the whole collection | **Extract all…** copies eligible ZIPs first, then builds supported games. Review the counts and save folder before confirming. |
| Rebuild one game | Select the game and choose **Extract game…**. Expand **Extraction details** to see required files and ZIP names. |
| Copy archives that came with games, including ZIP-only collections | **Copy ZIPs…** previews the archives and their destinations without rebuilding games. |
| Gather loose BIOS files independently | **Collect BIOS…** uses your existing Games and Save folders. |

**Extract all…** becomes available when at least one game is ready to extract. If you only have ZIPs, use **Copy ZIPs…**.

**Include BIOS** sits beside **Extract all…**. It starts checked and remembers your choice. Uncheck it to skip loose BIOS collection and bundled BIOS ZIPs in a batch. Single-game extraction still collects BIOS files. The checkbox has no effect on **Copy ZIPs…** or **Collect BIOS…**.

<details>
<summary>Compare the confirmation with BIOS on and off</summary>

| Include BIOS checked · macOS | Include BIOS unchecked · Windows and Linux |
| --- | --- |
| ![Two archives including the BIOS ZIP](docs/screenshots/batch.png) | ![One game ZIP after excluding the BIOS](docs/screenshots/desktop-batch.png) |

</details>

The **Show** menu and search box only filter the list. **Ready to extract** shows games with the required raw files. **All supported games** also shows missing titles so you can check the expected folder names. **Extract all** always checks the full collection.

Metal Slug 3, Metal Slug 4 and The King of Fighters 2003 use their built-in converters automatically. Read the [set compatibility notes](#caution) before using a ROM manager.

### Progress, cancellation and backups

The sidebar marks each game **Queued**, **Working**, **Done**, **Failed**, **Skipped**, **Cancelled** or **Copied**. Select a finished title to **Open game log**. The **ZIPs copied** menu opens completed folders, including games without a module.

![Live batch with completed, failed, working and queued titles, a copied ZIP and the Cancel button](docs/screenshots/progress.png)

Click **Cancel** to stop, or quit the app and choose **Cancel and Quit**. An active save can finish first. Completed games and copied ZIPs stay in the save folder. Click **Scan** after cancelling to refresh the saved count.

| Location | What goes there |
| --- | --- |
| Save folder → `extracted_neogeo_games/` | Rebuilt sets, copied ZIPs and per-game logs |
| Save folder → `extracted_bios/` | Shared BIOS collection |
| Save folder → `project_files/backups/` | Previous game results moved aside before replacement |
| Save folder → `project_files/` → `logs/`, `failed/` and `temp/` | Batch logs, failure reports and temporary files |

If a game fails, check **Folders → project_files/backups** for earlier results. **Folders → Show all paths** lists the working directories in Activity.

### Copy existing ZIPs

**Existing ZIP** means the game already has a matching archive. If there are no extractable game files, **Show ZIP** opens the archive’s location.

**A ZIP can appear in the scan and still be skipped.** For example, if you select a folder containing `Ghost Pilots/gpilots.zip`, the app recognises the filename. To qualify for top-level copying, the Ghost Pilots folder must also contain `neogeo.zip` somewhere inside it. ZIPs directly in the selected Games folder are outside this scope.

<details>
<summary>See a game that already contains its ROM ZIP</summary>

![Ghost Pilots with gpilots.zip and the Show ZIP button](docs/screenshots/existing-zip.png)

</details>

**Extract all** includes the first scope below. Use **Copy ZIPs…** to review files or copy them independently.

- **Top-level folders** checks each folder directly inside the Games folder, including games without a supported module.
- **Detected games only** checks folders identified by the raw file scan, including nested games, and groups copies by title.

Both scopes look for `neogeo.zip` anywhere under each candidate folder. **Copy ZIPs…** copies every ZIP in a qualifying folder, including unrelated archives. It copies game ZIPs as-is without verifying their contents and processes the bundled BIOS separately. Originals stay in place. In the preview below, Ghost Pilots qualifies and Last Resort is skipped.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/desktop-zips-dark.png">
  <img src="docs/screenshots/desktop-zips-light.png" width="665" alt="ZIP review with two eligible Ghost Pilots archives and the reason Last Resort was skipped">
</picture>

<details>
<summary>See the macOS ZIP review</summary>

<img src="docs/screenshots/copy-zips.png" width="640" alt="macOS ZIP review with the two collection scopes">

</details>

### Collect loose BIOS files

**Collect BIOS…** scans your Games folder and adds matches to `extracted_bios/` in the Save folder. It checks known hashes, stores supported extras separately and keeps conflicting files in the shared collection. Use **Copy ZIPs…** for bundled `neogeo.zip` archives.

<img src="docs/screenshots/bios.png" width="590" alt="BIOS collection using the existing Games and Save folders">

**Use custom folders for this collection** lets you choose a separate game BIOS destination and optionally update a master collection. Use a dedicated destination. The collector may replace loose files and rebuild or remove BIOS ZIPs there.

## Build from source

Download or clone the [main branch](https://github.com/DrRetroMod/neogeo-rom-extractor/tree/main). Run these commands from its root with Python 3.13.

<details>
<summary>Windows PowerShell</summary>

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop.txt
.\.venv\Scripts\pythonw.exe -B ng_ui.py
```

</details>

<details>
<summary>Linux</summary>

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-desktop.txt
.venv/bin/python -B ng_ui.py
```

</details>

<details>
<summary>macOS</summary>

On Apple silicon, install the macOS developer tools and the Python 3.13 framework from python.org, then rebuild the native app.

```sh
sh build.sh
```

</details>

Run `python -B -m unittest discover -s tests -v` with the virtual environment activated, or use `python3.13` on macOS. The tests use temporary files. Qt integration tests run offscreen when PySide6 is installed and are skipped otherwise.

### Build the downloads

Build on each target system using Python 3.13. The output goes into `dist/`.

- **Windows x64 and Linux x86-64** · Activate your virtual environment, install the build dependencies with `python -m pip install -r packaging/requirements-build.txt`, then run `python -B packaging/portable.py`. For Linux releases, build on Ubuntu 22.04 with `binutils`, `curl`, `squashfs-tools` and `zsync` installed. Attach the generated `.zsync` file to the GitHub release next to the AppImage, so that AppImageUpdate can find it. Packaging rejects bundled binaries that require glibc newer than 2.35. The Linux workflow also checks that the main window opens and stays visible offline on X11. The build launches the packaged app offscreen and checks scanning and copying with temporary files.
- **Apple silicon** · Run `sh packaging/build-mac.sh` to compile the SwiftUI app, bundle Python and the worker, sign locally and create the DMG.

### Sign a release

`ng_version.py` holds the version for every platform and the public half of the release key. The apps only install updates signed with the private half.

1. The private key is `~/.config/neogeo-rom-extractor/update.key`, made once by `sh packaging/sign.sh key`. Keep a copy somewhere safe and never commit it. Without it, installed apps can’t be sent updates.
2. Build all three downloads with the `ng_version.py` that holds the matching public key and put them in one folder.
3. Run `sh packaging/sign.sh sign FOLDER`, then attach the new `update.json` to the GitHub release with the downloads. Publish the release only after all files are attached.

## Currently Supported Games

The extractor supports 30 titles. Each game needs a compatible PC release with the expected local files. Select **All supported games** in the app to check folder names and required files.

- 3 Count Bout
- Alpha Mission II
- Art of Fighting 3
- Crossed Swords
- Ghost Pilots
- King of the Monsters 2
- Kizuna Encounter - Super Tag Battle
- Last Resort
- Magician Lord
- Metal Slug
- Metal Slug 2
- Metal Slug 3 (contributed by terminatorhex)
- Metal Slug 4 (see Caution)
- Metal Slug X
- Mutation Nation
- Ninja Commando
- Ninja Master's
- Over Top
- Robo Army
- Samurai Shodown IV
- Sengoku
- Sengoku 2
- Soccer Brawl
- Super Sidekicks
- The King of Fighters 2003 (see Caution)
- The Last Blade
- The Last Blade 2
- The Super Spy
- Top Hunter
- Twinkle Star Sprites

## Caution

**Metal Slug 4** (`mslug4h`) and **The King of Fighters 2003** (`kof2003h`) combine parent files with clone or set-specific files. Neither output is a complete parent set.

Compatibility depends on the emulator and ROM set version. Keep the ZIPs produced by the extractor intact.

Be careful when processing them through a ROM manager such as RomVault. A ROM manager may try to delete, rename, move, rebuild, or merge them into a different set structure.

<a id="basic-usage"></a>

## Command line

The original terminal menu and command-line options remain available for scripting and troubleshooting. Desktop users can skip this section and [open the app](#get-the-app).

**The command line uses its own folder layout.** It scans the folders beside the extractor directory and writes `extracted_neogeo_games/`, `extracted_bios/` and working files inside the extractor directory. It ignores the desktop app’s saved folder choices. Use the desktop app if your games are on a read-only drive or you want to choose a separate destination.

```text
Collection/
├── Ghost Pilots/
├── Metal Slug/
└── Neo Geo Extractor/
    ├── neogeo_extractor.py
    ├── project_files/
    ├── extracted_neogeo_games/
    └── extracted_bios/
```

For the optional CLI, [download the source](https://github.com/DrRetroMod/neogeo-rom-extractor/archive/refs/tags/v1.5.0.zip) and use [Python](https://www.python.org/downloads/) 3.10 or newer. The CLI uses the standard library. In the directory containing `neogeo_extractor.py`, run `py neogeo_extractor.py` on Windows or `python3 neogeo_extractor.py` on macOS and Linux.

Run the command by itself to open the interactive menu, or append one option. For example, `python3 neogeo_extractor.py --dry-run` checks which games are available.

| Option | Action |
| --- | --- |
| `--show-paths` | Check the scan and output locations. |
| `--list-modules` | Show game IDs and installed modules. |
| `--dry-run` | Detect game files without extracting. The CLI still creates its working directories. |
| `--game 3countb` | Extract 3 Count Bout. Replace `3countb` with another game ID to change titles. |
| `--all` | Copy qualifying ZIPs from top-level folders, then process all detected games with BIOS collection enabled. |
| `--collect-existing-zips` | Copy qualifying ZIPs from top-level folders without rebuilding games. |

## Game Modules

The desktop apps and CLI use the same extraction engine in `neogeo_extractor.py`. Each module in `project_files/game_modules/` defines how to find a game and rebuild its ROM set. Scanning checks folder names, required files and any minimum sizes specified by the module. Extraction starts only when requested.

Modules define how to slice and join files, find data by CRC32, apply patches and convert graphics or audio. Some games use a custom converter. Shared Neo Geo routines live in `project_files/neogeo/`, BIOS handling in `project_files/bios/` and patch data in `project_files/game_modules/patch_data/`.

## Output

The extractor creates rebuilt ROM ZIPs for supported games when the source files match the expected data.

Output files are generated locally and are not included in this repository.

Generated output may contain copyrighted ROM or BIOS data extracted from the user's local source files. Generated files are for the user's own lawful local use and must not be committed to this repository or redistributed unless the user has the legal right to do so.

## Verification

The extractor checks rebuilt files against the module’s expected sizes and hashes where available. Check the game log for failures. A copied game ZIP keeps its original contents and receives no ROM verification.

## What This Project Does Not Include

This repository does not include:

- Neo Geo ROMs
- Neo Geo BIOS files
- MAME ROM sets
- game executables
- Steam, GOG, or Amazon game data
- copyrighted game assets
- decryption keys
- tools for downloading games
- instructions for piracy

## Third-party software

All three downloads include CPython. The macOS interface uses SwiftUI. Windows and Linux bundle Qt, PySide6 Essentials, Shiboken 6.8.3 and [cryptography](https://github.com/pyca/cryptography) using PyInstaller. See the [Qt sources](https://download.qt.io/archive/qt/6.8/6.8.3/), [Qt for Python sources](https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.8.3), [LGPL licence](packaging/LGPL-3.0.txt) and [build scripts](packaging/). Linux uses the [AppImage runtime](https://github.com/AppImage/type2-runtime/releases/tag/20251108).

## Credits and Acknowledgements

This project was informed by, adapted from, or cross-checked against earlier Neo Geo extraction, conversion, preservation, and emulation work.

Some sources were used as direct implementation references. Others were used for research, comparison, testing, or validation only. Inclusion here does not necessarily mean that code or data from that source is included in this repository, except where direct reuse is specifically stated below.

### Projects and code references

The following projects were useful while developing this extractor:

- [NGPrimeClaim](https://github.com/Lx32/NGPrimeClaim) by Lx32
- [mslug-rom-extractor](https://github.com/terminatorhex/mslug-rom-extractor) by terminatorhex
- [goNCommand](https://github.com/lioneltrs/goNCommand) by Lionel Cordesses — important reference for several extraction workflows, including Kizuna Encounter, Metal Slug 4, and The King of Fighters 2003.

Where code, logic, offsets, extraction layouts, patch behaviour, conversion behaviour, or command-line workflows have been adapted from these projects, credit should also remain in the relevant source files or game modules.

### Research notes and discussions

The following public notes, blog posts, scripts, and discussions were also used for research, comparison, or cross-checking:

- [goNCommand issue #13](https://github.com/lioneltrs/goNCommand/issues/13)
- alhumbra’s notes: https://milkchoco.info/archives/8695
- scrap-a’s notes: http://blog.livedoor.jp/scrap_a/archives/37910430.html
- Tomasz Bednarz’s related work and notes, 2023
- Lionel Cordesses’ KOF 2003 extraction/build script work, 2025

These references were especially useful for understanding The King of Fighters 2003, CMC-related processing, encrypted Neo Geo content, and ROM-set reconstruction.

### Special thanks to terminatorhex

Special thanks to terminatorhex for the `mslug-rom-extractor` project, for your help understanding your code a little better, for working on Metal Slug 3 with me, and for the Metal Slug X JSON patch data reused in this project.

The Metal Slug X JSON patch data in this repository is directly reused from `mslug-rom-extractor`, with the file renamed for this project and credited here.

If it wasn't for your work this project wouldn't exist

- mslug-rom-extractor: https://github.com/terminatorhex/mslug-rom-extractor

### Tools, algorithms, data, and reimplemented processing

Some extraction steps were researched, compared against, directly reused, adapted from, or independently reimplemented after studying earlier tools, scripts, data files, or commercial release workflows.

This does not necessarily mean that every referenced file, tool, script, or data file is included in this repository, used directly, or copied as-is. Where external code, data, logic, offsets, patch rules, or workflows have been directly reused or adapted, credit is given in this README.

- The Kizuna Encounter, Metal Slug 4, and The King of Fighters 2003 extraction modules were informed by `goNCommand` by Lionel Cordesses.
- `neo-cmc` was used as a reference point for CMC-related Neo Geo processing.
- `tileswap` logic was used as a reference point for graphics/tile data rearrangement where required.
- `tiles2crom` logic was used as a reference point for converting tile data into Neo Geo C-ROM-compatible output where required.
- `unswizzle` behaviour was studied from NGPrimeClaim and independently adapted for this project.
- For Metal Slug 3, parts of the Python implementation were developed by studying the observable behaviour of the original `prog.exe` workflow from the legally obtained release, then replacing that workflow with independently written Python code.

Where behaviour has been independently reimplemented in this repository, the relevant source files should also include local credit comments explaining which external project, tool, script, data file, or workflow informed that implementation.

This project does not redistribute `neo-cmc`, `prog.exe`, commercial game executables, ROMs, BIOS files, encryption keys or copyrighted game assets.

### Emulator and validation references

Extracted files are checked against known emulator-compatible ROM layouts, names, sizes, and hashes where possible. Thanks are due to the contributors and maintainers of:

- [MAME](https://www.mamedev.org/)
- [FBNeo](https://github.com/finalburnneo/FBNeo)

Their ROM definitions, naming conventions, hash records, and long-term hardware documentation work are important validation references for this project.

### Affiliation disclaimer

This repository is not affiliated with, endorsed by, or maintained by SNK, Amazon, GOG, Steam, DotEmu, Code Mystics, MAME, FBNeo, Lx32, terminatorhex, Lionel Cordesses, Shigeshigeru, alhumbra, scrap-a, Tomasz Bednarz, or any other referenced project, contributor, publisher, distributor, or rights holder.

Use of a source as a reference does not necessarily mean this repository contains code from that source. Some sources were used only for comparison, verification, or background research.

Any mistakes, omissions, or project-specific implementation choices in this repository are my own.

## Disclaimer

This project is provided for lawful personal preservation, backup, research, and interoperability purposes.

The author is not responsible for how users obtain, use, distribute, or handle copyrighted material. Users are responsible for complying with all applicable laws in their own country or region.

## Contributing

Contributions may be considered once the project structure has stabilised.

Useful contributions include:

- new game modules
- hash verification improvements
- clearer error messages
- documentation improvements
- testing against legally owned releases

Do not submit ROMs, BIOS files, copyrighted game data, or proprietary assets.

## Legal Notice

This project does **not** include, distribute, download, or provide access to ROMs, BIOS files, game executables, game data, or other copyrighted game assets.

You must provide your own legally obtained source files.

This tool is intended for users who own the relevant games and want to extract their own local copies for personal use, preservation, backup, or emulator compatibility.

Do not use this project to obtain, distribute, or share copyrighted game data that you do not have the legal right to use.

The author does not endorse piracy or copyright infringement.

## License

This project is released under the GNU General Public License v3.0 or later.

See the `LICENSE` file for the full license text.

The project’s SPDX licence identifier is

```text
GPL-3.0-or-later
```

You may use, modify, and redistribute this extractor under the terms of the GPLv3 or any later version of the GPL.

If you redistribute this project or modified versions of it, you must preserve the license terms and provide the corresponding source code.
