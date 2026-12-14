# <img src="NG-Extract.png" alt="NG Extract" width="64" height="64" align="middle"> Neo Geo ROM Extractor

Rebuild MAME ROM sets from [30 supported Neo Geo PC games](#currently-supported-games) you own. The app can also copy ROM ZIPs bundled with a game and collect BIOS files.

[Get the app](#get-the-app) · [First scan](#first-scan) · [Copy existing ZIPs](#copy-existing-zips) · [BIOS](#collect-loose-bios-files) · [Build from source](#build-from-source) · [Command line](#basic-usage)

![The Windows and Linux interface showing six games ready to extract, two bundled ROM ZIPs and the Include BIOS checkbox beside Extract all](docs/screenshots/desktop.png)

<details>
<summary>See the macOS interface</summary>

![The native macOS app with Crossed Swords selected in Your games](docs/screenshots/library.png)

</details>

*Screenshots show sample folders and placeholder files. The Windows and Linux screenshots use the shared Qt interface rendered offscreen. No games or BIOS files are included.*

## Get the app

| Platform | Download | Open |
| --- | --- | --- |
| Windows 10 and later, x64 | [Windows ZIP](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/download/v1.3.0/Neo-Geo-Extractor-Windows-x64.zip) | `Neo Geo Extractor.exe` |
| Linux desktop, x86-64 | [Linux tar.gz](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/download/v1.3.0/Neo-Geo-Extractor-Linux-x64.tar.gz) | `Neo Geo Extractor` |
| macOS 14 and later, Apple silicon | [macOS ZIP](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/download/v1.3.0/Neo-Geo-Extractor-macOS-arm64.zip) | `Neo Geo Extractor.app` |

**Extract the whole archive** to a writable location outside your games folder. Keep the app, runtime, scripts and `project_files/` together. The extractor saves logs and backups beside the app. All three downloads include Python. The Windows and Linux builds also include Qt.

- **Windows** may show a warning because the launcher is unsigned.
- **Linux** needs a glibc-based distribution with a graphical session, OpenGL and the X11 or Wayland libraries for Qt. Extract the `.tar.gz` with file permissions intact. On Debian and Ubuntu, `libxcb-cursor0` supplies the XCB cursor library.
- **macOS** may block the app because it is ad-hoc signed and has not been notarized by Apple.

[Release notes](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/tag/v1.3.0) · [SHA-256 checksums](https://github.com/DrRetroMod/neogeo-rom-extractor/releases/download/v1.3.0/SHA256SUMS.txt)

## First scan

1. Choose **Games folder**. Select one installed game or the folder containing your collection.
2. Choose **Save folder**. Pick a writable location outside your games folder.
3. The app scans automatically. **Your games** shows titles with extractable files, a matching ROM ZIP or both. Click **Scan** to refresh after installing more games.

**The games folder stays read-only.** The app remembers both locations. If a drive is disconnected, it asks you to reconnect it or replace the missing folder. Opening the app never starts an extraction or a copy.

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

**Include BIOS** sits beside **Extract all…**. It starts checked and remembers your choice. Uncheck it to skip loose BIOS collection and bundled BIOS ZIPs in a batch. Single-game extraction still collects BIOS files.

<details>
<summary>Compare the confirmation with BIOS on and off</summary>

| Include BIOS checked · macOS | Include BIOS unchecked · Windows and Linux |
| --- | --- |
| ![Two archives including the BIOS ZIP](docs/screenshots/batch.png) | ![One game ZIP after excluding the BIOS](docs/screenshots/desktop-batch.png) |

</details>

The **Show** menu and search box only filter the list. **Ready to extract** shows games with the required raw files. **All supported games** also shows missing titles so you can check the expected folder names. **Extract all** always checks the full collection.

Metal Slug 3, Metal Slug 4 and The King of Fighters 2003 use their built-in converters automatically. Read the [set compatibility notes](#caution) before using a ROM manager.

### Progress, cancellation and backups

The sidebar marks each game **Queued**, **Working**, **Done**, **Failed**, **Skipped** or **Copied**. Select a finished title to **Open game log**. The **ZIPs copied** menu opens completed folders, including games without a module.

![Live batch with completed, failed, working and queued titles, a copied ZIP and the Cancel button](docs/screenshots/progress.png)

Click **Cancel** to stop, or quit the app and choose **Cancel and Quit**. An active save can finish first. Completed games and copied ZIPs stay in the save folder. Click **Scan** after cancelling to refresh the saved count.

Games go into `extracted_neogeo_games/` and the shared BIOS collection goes into `extracted_bios/` under the save folder. When replacing game results, the app moves previous output to `project_files/backups/` beside the extractor. If a game fails, check **Folders → project_files/backups**. **Folders → Show all paths** lists the working directories in Activity.

### Copy existing ZIPs

A game marked **Existing ZIP** already has an archive with a matching filename. **Show ZIP** opens its folder. The scan checks the name only. It does not verify the archive contents.

<details>
<summary>See a game that already contains its ROM ZIP</summary>

![Ghost Pilots with gpilots.zip and the Show ZIP button](docs/screenshots/existing-zip.png)

</details>

**Extract all** includes the first scope below. Use **Copy ZIPs…** to review files or copy them independently.

- **Top-level folders** checks each folder directly inside the Games folder, including games without a supported module.
- **Detected games only** checks folders identified by the raw file scan, including nested games, and groups copies by title.

Both scopes look for `neogeo.zip` anywhere under each candidate folder. **Copy ZIPs copies every ZIP in a qualifying folder**, including unrelated archives. Originals stay in place. In this example Ghost Pilots qualifies and Last Resort is skipped.

<img src="docs/screenshots/desktop-zips.png" width="665" alt="ZIP review with two eligible Ghost Pilots archives and the reason Last Resort was skipped">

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

Run `python -B -m unittest discover -s tests -v` with the same interpreter to check the app using temporary files. The Qt tests run offscreen when PySide6 is installed.

On macOS or Linux, `sh packaging/build.sh` downloads the two Python runtimes, Qt wheels and cross-compiler into a temporary directory, then creates the Windows and Linux archives under `dist/`. On Apple silicon, `sh packaging/build-mac.sh` rebuilds the app and creates the macOS ZIP with its own Python runtime. The builds exclude user settings, games, logs, backups and extracted files.

## Project Status

This project is in active development.

Supported games are added through individual game modules in `project_files/game_modules/`. Each module defines the source layout, expected file slices, output names, hashes, and any game-specific extraction behaviour required for that title.

## Currently Supported Games

The following games are supported (30 in total so far):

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

Some listed titles are marked as work in progress or caution where support is incomplete, unusual, or not fully parent-set compatible.

## Caution

`Metal Slug 4` and `The King of Fighters 2003` are not full parent-set extractions. They are rebuilt using a mixture of parent files and clone or set-specific files.

They should work in MAME and FBNeo, possibly with some emulator or ROM-set settings adjusted, but they are best left in the ZIP files produced by this extractor.

Be careful when processing them through a ROM manager such as RomVault. A ROM manager may try to delete, rename, move, rebuild, or merge them into a different set structure.

## Features

- Desktop interfaces for Windows, Linux and macOS with progress, cancellation and saved folder choices
- Modular per-game extraction system
- General-purpose extraction core
- Game-specific logic kept inside game modules
- Easy-to-use interactive terminal menu for normal use
- Recursive source-folder detection for supported game releases
- Source-file processing using module-defined operations
- Existing source ZIP collection from top-level game folders where `neogeo.zip` is detected
- Hash-based file verification
- Output ZIP creation for supported Neo Geo titles
- Designed for preservation and personal-use extraction workflows
- No ROMs, BIOS files, or copyrighted game assets included

## Supported Sources 

This extractor is intended for supported PC releases of Neo Geo games, such as legally purchased storefront releases where the required source data is available locally.

Support varies per game. Each supported title requires a matching game module.

## Source Detection and Existing ZIP Collection

When run, the extractor scans the nearby supported game folders for recognised releases.

Game detection is controlled by each game module. A module can define expected folder names, source subfolders, required source files, and minimum source-file sizes.

Once a supported game source is detected, the extractor builds the required ROM files from the detected source files using the operations declared in that game module. Depending on the game, this may include slicing source files, joining slices, choosing slices conditionally, searching for a slice by CRC32, applying byte patches, re-encoding DotEmu SFIX or tile data, decoding Neo Geo 4bpp tile data, assembling chunks, or running a custom converter.

The normal extraction process creates new output ZIPs from the processed and verified files. These generated ZIPs are written to the `extracted_neogeo_games/` folder.

During batch extraction or when using `--collect-existing-zips`, the extractor checks top-level game folders for `neogeo.zip`. It copies ZIPs from qualifying folders into `extracted_neogeo_games/`. Desktop batches skip BIOS archives when **Include BIOS** is unchecked.

Copied existing ZIPs are source or vendor ZIPs. They are not generated by the extractor and are not validated as rebuilt emulator output. This feature is intended to preserve existing ZIP files found alongside the supported game data, not to verify or rebuild them.

This feature is local-only. It does not verify ownership, legality, or redistribution rights for copied ZIP files. Users should not upload, commit, share, or redistribute copied ZIP files unless they have the legal right to do so.

## Project Structure

The desktop apps use three separate locations. The two folders you select can be on different drives.

```text
Workspace/
├── Games folder/
│   ├── 3 Count Bout/
│   ├── Metal Slug 4/
│   └── The King of Fighters 2003/
├── Save folder/
│   ├── extracted_neogeo_games/
│   └── extracted_bios/
└── Neo Geo Extractor/
    ├── Neo Geo Extractor.app/
    ├── Desktop.swift
    ├── ng_ui.py
    ├── ng_widgets.py
    ├── packaging/
    ├── build.sh
    ├── desktop.py
    ├── neogeo_extractor.py
    ├── project_files/
    │   ├── game_modules/
    │   │   ├── __init__.py
    │   │   ├── alpha_mission_ii.py
    │   │   ├── art_of_fighting_3.py
    │   │   ├── crossed_swords.py
    │   │   └── ...
    │   ├── bios/
    │   │   ├── __init__.py
    │   │   └── neogeo_bios.py
    │   └── neogeo/
    │       ├── __init__.py
    │       ├── cmc.py
    │       ├── pcm2.py
    │       └── pvc.py
    ├── README.md
    └── LICENSE
```

The desktop apps scan the Games folder you choose. The command-line extractor scans the parent of the extractor folder, so place it inside your collection when using the CLI.

The extractor creates `extracted_neogeo_games/` and `extracted_bios/` locally. Temporary files, backups, failed extraction reports and batch logs live under `project_files/` in `temp/`, `backups/`, `failed/` and `logs/` respectively.

## Requirements

For the command-line extractor on Windows, macOS or Linux, you need the following.

- Python 3.10 or newer
- A legally obtained supported game release
- Local access to the required source files for that game

## Installing Python

Python 3.10 or newer is recommended for this project.

Check whether Python is already installed:

```bash
python3 --version
```

On Windows, use:

```powershell
python --version
```

or:

```powershell
py --version
```

If the version shown is Python 3.10 or newer, Python is ready for this extractor.

### Windows

Install Python from the official Python website:

- https://www.python.org/downloads/

During installation, enable **Add python.exe to PATH** if the installer offers that option.

After installation, open PowerShell and check:

```powershell
python --version
```

If that does not work, try:

```powershell
py --version
```

To run the extractor on Windows:

```powershell
python neogeo_extractor.py
```

If your system uses the Python Launcher, this may also work:

```powershell
py neogeo_extractor.py
```

### macOS

Install Python from the official Python website:

- https://www.python.org/downloads/macos/

After installation, open Terminal and check:

```bash
python3 --version
```

To run the extractor on macOS:

```bash
python3 neogeo_extractor.py
```

### Linux

Many Linux distributions already include Python 3. Check first:

```bash
python3 --version
```

If Python 3 is not installed, install it using your distribution package manager.

On Ubuntu, Debian, Linux Mint, or similar:

```bash
sudo apt update
sudo apt install python3
```

On Fedora:

```bash
sudo dnf install python3
```

On Arch Linux or Manjaro:

```bash
sudo pacman -S python
```

To run the extractor on Linux:

```bash
python3 neogeo_extractor.py
```

### Notes

This project currently uses Python's standard library and does not require installing extra Python packages with `pip`.

If both `python` and `python3` are available on your system, prefer `python3` on macOS and Linux.

## Basic Usage

Place the `NeoGeo ROM Extractor` folder inside the same folder that contains your supported game folders, such as an Amazon Games, Steam, GOG, or custom game folder.

Run the extractor from the command line:

```bash
python3 neogeo_extractor.py
```

On Windows, use:

```powershell
python neogeo_extractor.py
```

By default, the script opens an interactive terminal menu.

From the menu, you can choose:

```text
[1] Extract one game
[2] Extract all detected games
[3] Dry run / detect available games only
[4] List installed game modules
[5] Show paths
[6] Collect existing ZIPs from all folders
[Q] Quit
```

The menu is intended for normal use. The command-line options below are mainly useful for testing, automation, troubleshooting, or batch workflows.

Useful command-line options:

```bash
python3 neogeo_extractor.py --dry-run
python3 neogeo_extractor.py --list-modules
python3 neogeo_extractor.py --show-paths
python3 neogeo_extractor.py --all
python3 neogeo_extractor.py --game GAME_ID
python3 neogeo_extractor.py --collect-existing-zips
```

On Windows, use `python` instead of `python3` if that is how Python is installed:

```powershell
python neogeo_extractor.py --dry-run
python neogeo_extractor.py --list-modules
python neogeo_extractor.py --show-paths
python neogeo_extractor.py --all
python neogeo_extractor.py --game GAME_ID
python neogeo_extractor.py --collect-existing-zips
```

## Game Modules 

Game modules are stored in:

```text
project_files/game_modules/
```

Game-specific information belongs in the relevant module, not in the core extractor.

Examples of game-specific data include:

- source filenames
- ROM slice offsets
- expected CRC32 values
- expected SHA1 values
- output ROM names
- patch rules
- game-specific quirks
- notes about unusual source layouts

The main extractor should remain as generic as possible.

## Output

The extractor creates rebuilt ROM ZIPs for supported games when the source files match the expected data.

Output files are generated locally and are not included in this repository.

Generated output may contain copyrighted ROM or BIOS data extracted from the user's local source files. Generated files are for the user's own lawful local use and must not be committed to this repository or redistributed unless the user has the legal right to do so.

## Verification 

This project is verification-focused.

Where possible, extracted files are checked against expected hashes before final ZIP creation. If source files do not match the expected data, the extractor should fail rather than silently creating incorrect output.

## What This Project Does Not Include 

This repository does not include:

- Neo Geo ROMs
- Neo Geo BIOS files
- MAME ROM sets
- game executables
- Steam, GOG, or Amazon game data
- copyrighted assets
- decryption keys
- tools for downloading games
- instructions for piracy

## Third-Party Tools

Some modules may support or reference external tools for specialised Neo Geo processing.

This repository does not include third-party binaries unless their licence clearly permits redistribution. Users are responsible for obtaining or building any optional external tools from lawful sources.

Do not submit third-party binaries unless their redistribution licence is clear and compatible with this project.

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

This project does not redistribute `neo-cmc`, `prog.exe`, commercial game executables, third-party scripts, ROMs, BIOS files, encryption keys, or copyrighted game assets.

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

This project does **not** include, distribute, download, or provide access to ROMs, BIOS files, game executables, game data, or any other copyrighted assets.

You must provide your own legally obtained source files.

This tool is intended for users who own the relevant games and want to extract their own local copies for personal use, preservation, backup, or emulator compatibility.

Do not use this project to obtain, distribute, or share copyrighted game data that you do not have the legal right to use.

The author does not endorse piracy or copyright infringement.

## License

This project is released under the GNU General Public License v3.0 or later.

See the `LICENSE` file for the full license text.

The source files use the SPDX identifier:

```text
GPL-3.0-or-later
```

You may use, modify, and redistribute this extractor under the terms of the GPLv3 or any later version of the GPL.

If you redistribute this project or modified versions of it, you must preserve the license terms and provide the corresponding source code.
