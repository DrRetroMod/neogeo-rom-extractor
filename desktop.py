"""Data interface for the macOS app. Extraction stays in the original engine."""
import json
import sys
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import neogeo_extractor as engine


def emit(**data):
    print("@desktop " + json.dumps(data, default=str), flush=True)


def zip_inventory(names, detected=None):
    rows = []
    if detected is None:
        folders = [(p, p.name) for p in engine.iter_top_level_scan_folders()]
    else:
        folders = [(d.game_folder, d.title) for d in detected if d.found]
    for folder, title in folders:
        paths = engine.find_zip_files_under(folder)
        eligible = any(p.name.casefold() == "neogeo.zip" for p in paths)
        for path in paths:
            bios = path.name.casefold() == "neogeo.zip"
            known = path.stem.casefold() in names
            if not eligible and not known:
                continue
            target = engine.OUTPUT_DIR / engine.sanitize_folder_name(title)
            if bios:
                target /= "bios"
            rows.append(dict(path=str(path), kind="BIOS" if bios else "ROM name match" if known else "Other ZIP",
                             destination=str(target) if eligible else None,
                             reason=None if eligible else f"No neogeo.zip under {folder.name}"))
    if detected is not None:
        return rows
    for path in engine.SCAN_ROOT.glob("*.zip", case_sensitive=False):
        if path.is_file() and path.stem.casefold() in names:
            rows.append(dict(path=str(path), kind="ROM name match", destination=None,
                             reason="At source root. Only subfolders are collected."))
    return rows


def scan(modules, verbose=True):
    folders = engine.iter_candidate_folders()
    results = [engine.detect_game_source(module, folders) for module in modules]
    names = {m.game.get("mame_set", "").casefold() for m in modules}
    rows = zip_inventory(names)
    sources = {}
    for row in rows:
        path = Path(row["path"])
        if row["kind"] == "ROM name match":
            sources.setdefault(path.stem.casefold(), path)
    emit(inventory=rows)
    outputs = {}
    for path in engine.OUTPUT_DIR.rglob("*.zip", case_sensitive=False):
        if path.stem.casefold() in names and path.is_file():
            outputs.setdefault(path.stem.casefold(), path)
    for module, result in zip(modules, results):
        name = module.game.get("mame_set", "").casefold()
        emit(detection=dict(asdict(result), archive=sources.get(name), existing=outputs.get(name)))
    if verbose:
        engine.print_detection_results(results)
        for label, matches in [("Source ZIP", sources), ("Output ZIP", outputs)]:
            for path in matches.values():
                print(f"{label} (filename match only): {path}")
    count = sum(r.found for r in results)
    source_label = "game source" if count == 1 else "game sources"
    zip_label = "existing ROM ZIP" if len(sources) == 1 else "existing ROM ZIPs"
    summary = f"{count} {source_label} · {len(sources)} {zip_label} · {len(outputs)} already in output"
    if not count and not sources:
        summary = f"No supported games found · {len(outputs)} already in output"
    ready = sum(bool(row["destination"]) for row in rows)
    if ready:
        summary += f" · {ready} to copy incl. BIOS"
    emit(summary=summary)


def direct_converter(module):
    return (callable(getattr(module.loaded_module, "run_custom_converter", None))
            and callable(getattr(module.loaded_module, "convert", None)))


def convert_one(modules, game_id, source, output):
    module = engine.find_module_by_id(modules, game_id)
    if not module or not direct_converter(module):
        raise ValueError("No standalone converter for that game.")
    if output.suffix.lower() != ".zip" or output.is_symlink():
        raise ValueError("Choose a ZIP file as the destination.")
    # Two standalone converters open the output before validation finishes.
    # Keep the user's existing file intact until conversion succeeds.
    with TemporaryDirectory(dir=output.parent) as work:
        staged = Path(work) / module.game["outputs"][0]["zip_name"]
        report = module.loaded_module.convert(source, staged, show_progress=True)
        staged.replace(output)
    for name, size, crc in report:
        print(f"{name}   {size} bytes   CRC32 {crc}")
    print(f"Created {output}")
    print(f"Suggested emulator check: mame -verifyroms {module.game['mame_set']}")
    emit(completed=f"Created {output.name}", reveal=output)


def bios_only(source, destination, master):
    if engine.collect_neogeo_bios is None:
        raise RuntimeError(engine.BIOS_IMPORT_ERROR)
    targets = [destination] + ([master] if master else [])
    if any(source.is_relative_to(p) for p in targets):
        raise ValueError("The BIOS source must be outside its output folders.")
    if master and (master.is_relative_to(destination) or destination.is_relative_to(master)):
        raise ValueError("Choose separate game and master BIOS folders.")
    result = engine.collect_neogeo_bios(source, destination, master, verbose=True)
    for match in result.matches:
        print(f"Confirmed: {match.output_name}")
    emit(completed=f"{len(result.matches)} BIOS matches · {len(result.game_extra_new_files)} new extras",
         reveal=destination)


def extraction_report(results, log, copied=None):
    counts = [sum(item.status == status for item in results)
              for status in ("SUCCESS", "FAILED", "NOT FOUND")]
    message = f"{counts[0]} succeeded · {counts[1]} failed · {counts[2]} without source"
    if copied is not None:
        message += f" · {copied} ZIPs copied"
    emit(completed=message, report=log, outcomes=[asdict(item) for item in results])


def main(action, folder, game_id="", destination="", master=""):
    root = Path(folder).resolve()
    if action in ("bios", "convert"):
        if not root.is_dir() or not destination:
            raise ValueError("Choose both a source and destination.")
        next(root.iterdir(), None)
        if action == "bios":
            bios_only(root, Path(destination).resolve(), Path(master).resolve() if master else None)
        else:
            convert_one(engine.load_game_modules(prepare_folders=False), game_id, root, Path(destination))
        return
    engine.SCAN_ROOT = root
    engine.INCLUDE_SCAN_ROOT = True
    target = Path(destination).resolve() if destination else engine.SCRIPT_DIR
    engine.OUTPUT_DIR = target / "extracted_neogeo_games"
    engine.EXTRACTED_BIOS_DIR = engine.MASTER_BIOS_DIR = target / "extracted_bios"
    engine.MASTER_BIOS_ZIP = engine.MASTER_BIOS_DIR / "neogeo.zip"
    engine.MASTER_BIOS_UNZIPPED_DIR = engine.MASTER_BIOS_DIR / "unzipped"
    modules = engine.load_game_modules(prepare_folders=False)
    if action == "library":
        for module in modules:
            game = module.game
            notes = []
            engine.write_game_notes(game, notes)
            emit(game=dict(id=game["id"], title=game["title"],
                           rom=game.get("mame_set") or "", file=module.module_path.name,
                           direct=direct_converter(module),
                           subfolders=game.get("source_subfolders", ["."]),
                           notes="\n".join(notes).strip(),
                           outputs=[entry["zip_name"] for entry in game["outputs"]],
                           required=game.get("required_source_files", []),
                           folders=game.get("search_folder_names", [])))
        return
    if action == "paths":
        engine.print_paths()
        return
    if not root.is_dir():
        raise ValueError("Choose an accessible folder containing your game folders.")
    next(root.iterdir(), None)
    if any(p.is_symlink() for p in (engine.OUTPUT_DIR, engine.MASTER_BIOS_DIR)):
        raise ValueError("Choose an output location without linked extraction folders.")
    if root in engine.SCRIPT_DIR.parents and root != engine.SCRIPT_DIR.parent:
        raise ValueError("Choose a more specific folder to keep extractor output out of the scan.")
    if any(path in (root, *root.parents) for path in
           (engine.OUTPUT_DIR, engine.PROJECT_FILES_DIR, engine.EXTRACTED_BIOS_DIR)):
        raise ValueError("Choose a source folder outside the extractor's output and project files.")
    if action == "scan":
        scan(modules)
        return
    if action == "preview":
        names = {m.game["mame_set"].casefold() for m in modules}
        emit(inventory=zip_inventory(names),
             detectedInventory=zip_inventory(names, engine.detect_all_games(modules)))
        return

    if not target.is_dir():
        raise ValueError("Output location unavailable. Choose an existing folder.")
    engine.ensure_base_folders()
    if action in ("collect", "collectDetected"):
        if action == "collectDetected":
            results = engine.collect_existing_zips_for_detected_games(modules)
        else:
            results = engine.collect_existing_zips_from_all_folders()
        for result in results:
            for path in result.copied_files or []:
                print(f"Copied to {path}")
        print(f"Copied {sum(r.copied_count for r in results)} ZIPs.")
    elif action == "all":
        extraction_report(*engine.extract_all_games(modules))
    elif action == "one":
        module = engine.find_module_by_id(modules, game_id)
        if not module:
            raise ValueError("Game module unavailable. Reopen the app to refresh.")
        result = engine.extract_one_game(module)
        extraction_report([result], result.log_path)
    else:
        raise ValueError(action)
    scan(modules, verbose=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
