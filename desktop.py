"""Data interface for the desktop apps. Extraction stays in the original engine."""
import _thread
import json
import os
import signal
import stat
import sys
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import neogeo_extractor as engine


def emit(**data):
    print("@desktop " + json.dumps(data, default=str), flush=True)


def protect_inputs(roots):
    """Keep the desktop worker's writes out of the game and tool input trees."""
    protected = {root.resolve() for root in roots}
    identities = set()
    for root in protected:
        if root.exists():
            info = root.stat()
            identities.add((info.st_dev, info.st_ino))

    def check(path, *, tree=False):
        path = Path(os.fsdecode(path)).resolve()
        if tree and any(root.is_relative_to(path) for root in protected):
            raise ValueError("This destination contains your game files. Choose a separate folder.")
        # Check filesystem identities as well as names for case-insensitive volumes.
        for part in (path, *path.parents):
            if part in protected:
                raise ValueError("The games folder is read-only. Choose a save location outside it.")
            try:
                info = part.stat()
            except FileNotFoundError:
                continue
            if (info.st_dev, info.st_ino) in identities:
                raise ValueError("The games folder is read-only. Choose a save location outside it.")
            if part == path and stat.S_ISREG(info.st_mode) and info.st_nlink > 1:
                raise ValueError(f"Cannot safely overwrite a hard-linked file: {path}")

    # Each desktop action runs in its own Python process. Check actual write
    # targets too, including links inside previously created output directories.
    def guard(event, args):
        if event == "open":
            path, _, flags = args
            if not isinstance(path, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                check(path)
        elif event in ("os.mkdir", "os.remove", "os.rmdir", "os.chmod", "os.utime", "os.chflags"):
            if not isinstance(args[0], int) and os.path.isabs(args[0]):
                check(args[0])
        elif event == "shutil.rmtree":
            check(args[0], tree=True)
        elif event == "os.rename":
            check(args[0], tree=True)
            check(args[1], tree=True)

    sys.addaudithook(guard)
    return check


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
            bios = path.name.casefold() in engine.BIOS_ARCHIVES
            known = path.stem.casefold() in names
            if not eligible and not known:
                continue
            target = engine.OUTPUT_DIR / engine.sanitize_folder_name(title)
            if path.name.casefold() == "neogeo.zip":
                target /= "bios"
            rows.append(dict(path=str(path), kind="BIOS" if bios else "ROM name match" if known else "Other ZIP",
                             destination=str(target) if eligible else None,
                             reason=None if eligible else f"No neogeo.zip under {folder.name}"))
    if detected is not None:
        return rows
    for path in engine.SCAN_ROOT.glob("*.[zZ][iI][pP]"):
        if path.is_file() and path.stem.casefold() in names:
            rows.append(dict(path=str(path), kind="ROM name match", destination=None,
                             reason="At the top of the games folder. Only subfolders are collected."))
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
    for path in engine.OUTPUT_DIR.rglob("*.[zZ][iI][pP]"):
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
    source_label = "game to extract" if count == 1 else "games to extract"
    zip_label = "existing ROM ZIP" if len(sources) == 1 else "existing ROM ZIPs"
    summary = f"{count} {source_label} · {len(sources)} {zip_label} · {len(outputs)} already saved"
    if not count and not sources:
        summary = f"No supported games found · {len(outputs)} already saved"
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


def bios_only(source, destination, master, cancel):
    if engine.collect_neogeo_bios is None:
        raise RuntimeError(engine.BIOS_IMPORT_ERROR)
    targets = [destination] + ([master] if master else [])
    if any(source.is_relative_to(p) for p in targets):
        raise ValueError("The BIOS source must be outside its output folders.")
    if master and (master.is_relative_to(destination) or destination.is_relative_to(master)):
        raise ValueError("Choose separate game and master BIOS folders.")
    result = engine.collect_neogeo_bios(source, destination, master, verbose=True, check_cancelled=cancel.check)
    for match in result.matches:
        print(f"Confirmed: {match.output_name}")
    emit(completed=f"{len(result.matches)} BIOS matches · {len(result.game_extra_new_files)} new extras",
         reveal=destination)


def show_copy(result):
    emit(copied=dict(title=result.title, count=result.copied_count, folder=result.output_folder,
                     names=[path.stem.casefold() for path in result.copied_files or []]))


def show_start(game_id):
    emit(started=game_id)


def show_result(result):
    emit(outcome=asdict(result))


def extraction_report(results, log, copied=None):
    counts = [sum(item.status == status for item in results)
              for status in ("SUCCESS", "FAILED", "NOT FOUND")]
    message = f"{counts[0]} succeeded · {counts[1]} failed · {counts[2]} without game files"
    if copied is not None:
        message += f" · {copied} {'ZIP' if copied == 1 else 'ZIPs'} copied"
    emit(completed=message, report=log, outcomes=[asdict(item) for item in results])


def listen_for_cancel():
    # The Qt client owns a private stdin pipe. No console, PID lookup or
    # platform-specific process termination is needed to cancel a Windows job.
    if os.read(sys.stdin.fileno(), 1) == b"C":
        _thread.interrupt_main()


def main(action, folder, game_id="", destination="", master="", games_folder="", *options):
    include_bios = action != "all" or "--no-bios" not in options
    cancel = engine.Cancellation()
    if "--cancellable" in options:
        signal.signal(signal.SIGINT, lambda *_: cancel.request())
        if hasattr(signal, "pthread_sigmask"):
            signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGINT})
        if "--cancel-pipe" in options:
            _thread.start_new_thread(listen_for_cancel, ())
        emit(cancellable=True)
    if action != "library" and (not folder.strip() or not destination.strip()):
        raise ValueError("Choose both the games folder and the save folder first.")
    root = Path(folder).resolve()
    inputs = {root}
    if games_folder:
        inputs.add(Path(games_folder).resolve())
    check = protect_inputs(inputs)
    if action in ("bios", "convert"):
        if not root.is_dir() or not destination:
            raise ValueError("Choose both a source and destination.")
        next(root.iterdir(), None)
        check(destination, tree=True)
        if master:
            check(master, tree=True)
        if action == "bios":
            bios_only(root, Path(destination).resolve(), Path(master).resolve() if master else None, cancel)
        else:
            convert_one(engine.load_game_modules(prepare_folders=False), game_id, root, Path(destination))
        return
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
    engine.SCAN_ROOT = root
    engine.INCLUDE_SCAN_ROOT = True
    target = Path(destination).resolve()
    engine.set_work_dir(target / "project_files")
    engine.OUTPUT_DIR = target / "extracted_neogeo_games"
    engine.EXTRACTED_BIOS_DIR = engine.MASTER_BIOS_DIR = target / "extracted_bios"
    engine.MASTER_BIOS_ZIP = engine.MASTER_BIOS_DIR / "neogeo.zip"
    engine.MASTER_BIOS_UNZIPPED_DIR = engine.MASTER_BIOS_DIR / "unzipped"
    if action == "paths":
        engine.print_paths()
        return
    if not root.is_dir() or not os.access(root, os.R_OK | os.X_OK):
        raise ValueError("The games folder is unavailable. Reconnect the drive or choose another folder.")
    next(root.iterdir(), None)
    check(target)
    check(engine.PROJECT_FILES_DIR, tree=True)
    if not target.is_dir() or not os.access(target, os.W_OK | os.X_OK):
        raise ValueError("The save folder is unavailable or read-only. Choose a writable folder.")
    for directory in (engine.OUTPUT_DIR, engine.MASTER_BIOS_DIR, engine.WORK_DIR):
        check(directory, tree=True)
        if directory.is_symlink() or (directory.exists() and
                (not directory.is_dir() or not os.access(directory, os.W_OK | os.X_OK))):
            raise ValueError(f"Cannot safely write to {directory}. Choose another save folder.")
    if root in engine.SCRIPT_DIR.parents and root != engine.SCRIPT_DIR.parent:
        raise ValueError("Choose a more specific folder to keep extractor output out of the scan.")
    if any(path in (root, *root.parents) for path in
           (engine.OUTPUT_DIR, engine.PROJECT_FILES_DIR, engine.EXTRACTED_BIOS_DIR)):
        raise ValueError("Choose a games folder outside the extractor’s generated folders and project files.")
    if action == "biosShared":
        if engine.collect_neogeo_bios is None:
            raise RuntimeError(engine.BIOS_IMPORT_ERROR)
        # Use the collector's additive master mode. Its replaceable per-game
        # output belongs in a disposable folder, never in the user's save root.
        cancel.check()
        with TemporaryDirectory(dir=target, prefix=".bios-") as work:
            result = engine.collect_neogeo_bios(
                root, work, engine.MASTER_BIOS_DIR, verbose=False, check_cancelled=cancel.check,
            )
        print(f"Scanned {root}")
        print(f"Shared BIOS collection: {engine.MASTER_BIOS_DIR}")
        for name in result.master_new_files + result.master_extra_new_files:
            print(f"Added {name}")
        for name in result.master_conflicts:
            print(f"Warning: kept existing file {name}")
        emit(completed=f"{len(result.matches)} BIOS matches · {len(result.master_new_files)} new · "
                       f"{len(result.master_extra_new_files)} new extras", reveal=engine.MASTER_BIOS_DIR)
        return
    if action == "scan":
        scan(modules)
        return
    if action == "preview":
        names = {m.game["mame_set"].casefold() for m in modules}
        emit(inventory=zip_inventory(names),
             detectedInventory=zip_inventory(names, engine.detect_all_games(modules)))
        return

    if action not in ("collect", "collectDetected", "one", "all"):
        raise ValueError(action)
    cancel.check()
    engine.ensure_base_folders(include_bios=include_bios)
    if action in ("collect", "collectDetected"):
        if action == "collectDetected":
            results = engine.collect_existing_zips_for_detected_games(modules, on_copy=show_copy, cancel=cancel)
        else:
            results = engine.collect_existing_zips_from_all_folders(on_copy=show_copy, cancel=cancel)
        for result in results:
            for path in result.copied_files or []:
                print(f"Copied to {path}")
        print(f"Copied {sum(r.copied_count for r in results)} ZIPs.")
    elif action == "all":
        extraction_report(*engine.extract_all_games(
            modules, protect_existing=True, on_start=show_start,
            on_result=show_result, on_copy=show_copy, cancel=cancel, include_bios=include_bios,
        ))
    elif action == "one":
        module = engine.find_module_by_id(modules, game_id)
        if not module:
            raise ValueError("Game module unavailable. Reopen the app to refresh.")
        show_start(game_id)
        result = engine.extract_one_game(module, cancel=cancel)
        show_result(result)
        extraction_report([result], result.log_path)
    if "--cancellable" in options:
        emit(cancellable=False)
    if not cancel.requested:
        scan(modules, verbose=False)


def run_cli():
    try:
        main(*sys.argv[1:])
    except engine.Cancelled:
        print("Cancelled. Completed games and copied ZIPs have been kept.")
        emit(cancelled=True)
    except Exception as error:
        print(str(error) or type(error).__name__, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    run_cli()
