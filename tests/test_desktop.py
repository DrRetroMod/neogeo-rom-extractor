"""Run with Python 3.13 -B -m unittest discover -s tests. No game data needed."""
import json
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import neogeo_extractor as engine

ROOT = Path(__file__).resolve().parents[1]


class DesktopTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        root = Path(workspace.name).resolve()
        self.tool = root / "App folder"
        self.source = root / "Game collection"
        self.target = root / "Save here"
        for p in (self.tool, self.source, self.target):
            p.mkdir()
        for script in ("neogeo_extractor.py", "desktop.py"):
            shutil.copy2(ROOT / script, self.tool)
        for part in ("bios", "game_modules", "neogeo"):
            shutil.copytree(ROOT / "project_files" / part, self.tool / "project_files" / part)
        self.modules = engine.load_game_modules(prepare_folders=False)

    def invoke(self, action, game="", destination=None, master="", expect_error=False, options=()):
        result = subprocess.run([sys.executable, "-B", self.tool / "desktop.py", action,
                                 self.source, game, destination or self.target, master, self.source, *options],
                                text=True, capture_output=True, cwd=self.tool)
        if expect_error:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return [json.loads(line[9:]) for line in result.stdout.splitlines()
                if line.startswith("@desktop ")]

    def extraction_report(self, action, game=""):
        events = self.invoke(action, game)
        report = next(event for event in events if "outcomes" in event)
        progress = [event for event in events[:events.index(report)]
                    if "started" in event or "outcome" in event]
        expected = [event for item in report["outcomes"]
                    for event in ({"started": item["game_id"]}, {"outcome": item})]
        self.assertEqual(progress, expected)
        return report

    def test_no_implicit_desktop_folders(self):
        for action in ("scan", "preview", "collect", "collectDetected", "one", "all", "biosShared",
                       "bios", "convert", "paths"):
            for games, target in (("", self.target), (self.source, "")):
                with self.subTest(action=action, games=games, target=target):
                    proc = subprocess.run([sys.executable, "-B", self.tool / "desktop.py",
                                           action, games, "alpham2", target],
                                          text=True, capture_output=True, cwd=self.tool)
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertIn("Choose both", proc.stderr)
        self.assertFalse(list(self.target.iterdir()))
        self.assertFalse((self.tool / "extracted_neogeo_games").exists())

    def test_invalid_folders_do_not_create_outputs(self):
        missing = self.target / "disconnected"
        self.assertIn("save folder", self.invoke("scan", destination=missing, expect_error=True))
        self.assertIn("save folder", self.invoke("all", destination=missing, expect_error=True))
        self.assertFalse(missing.exists())
        self.source = missing
        self.assertIn("games folder", self.invoke("collect", expect_error=True))
        self.assertFalse(list(self.target.iterdir()))

    def test_games_tree_is_read_only(self):
        original = self.source / "original.zip"
        original.write_bytes(b"keep")
        nested = self.source / "subfolder"
        nested.mkdir()
        alias = self.target / "linked-folder"
        try:
            alias.symlink_to(nested, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            alias = nested  # Windows accounts without symlink privileges
        for action, target in (("scan", self.source), ("all", nested),
                               ("collect", alias), ("collectDetected", self.source),
                               ("one", self.source), ("convert", original),
                               ("bios", nested)):
            with self.subTest(action=action):
                err = self.invoke(action, "mslug3_dotemu", target, expect_error=True)
                self.assertRegex(err, "read-only|contains your game files")
        self.assertIn("read-only", self.invoke("bios", master=nested, expect_error=True))
        self.assertEqual(original.read_bytes(), b"keep")
        self.assertEqual(list(nested.iterdir()), [])
        self.assertFalse((self.source / "extracted_neogeo_games").exists())

    def test_tool_input_does_not_replace_main_games_folder_protection(self):
        other = self.target / "tool-input"
        other.mkdir()
        for action, target in (("bios", self.source / "bios"), ("convert", self.source / "game.zip")):
            proc = subprocess.run([sys.executable, "-B", self.tool / "desktop.py", action,
                                   other, "mslug3_dotemu", target, "", self.source],
                                  text=True, capture_output=True, cwd=self.tool)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("read-only", proc.stderr)
        self.assertFalse(list(self.source.iterdir()))

    def test_work_folder_cannot_link_to_games(self):
        link = self.target / "project_files"
        try:
            link.symlink_to(self.source, target_is_directory=True)
        except OSError as error:
            if getattr(error, "winerror", None) == 1314:
                self.skipTest("Symlinks unavailable")
            raise
        self.invoke("all", expect_error=True)
        self.assertEqual(list(self.source.iterdir()), [])

    def test_nested_output_links_cannot_modify_originals(self):
        original = self.source / "sp_4s.bin"
        original.write_bytes(b"original")
        loose = self.target / "non_standard_extra_bios/unzipped"
        loose.mkdir(parents=True)
        linked = loose / original.name
        protected = self.source / "protected.bin"
        protected.write_bytes(b"keep")
        try:
            linked.symlink_to(protected)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
        else:
            self.assertIn("read-only", self.invoke("bios", expect_error=True))
            linked.unlink()
        linked.hardlink_to(protected)
        self.assertIn("hard-linked", self.invoke("bios", expect_error=True))
        self.assertEqual(protected.read_bytes(), b"keep")

    def test_library_and_all_source_layouts(self):
        library = [e["game"] for e in self.invoke("library")]
        self.assertEqual(len(library), 30)
        self.assertEqual({g["rom"] for g in library if g["direct"]}, {"kof2003h", "mslug3", "mslug4h"})
        expected = {}
        for module, ui in zip(self.modules, library, strict=True):
            game = module.game
            self.assertEqual(ui["id"], game["id"])
            self.assertEqual(ui["required"], game["required_source_files"])
            self.assertEqual(ui["outputs"], [game["mame_set"] + ".zip"])
            self.assertTrue(ui["notes"])
            if not ui["direct"]:
                self.assertCountEqual(game["outputs"][0]["files"], [f["output_name"] for f in game["files"]])
            for entry in game["files"]:
                for operation in entry["operations"]:
                    if "patch_file" in operation:
                        self.assertTrue(engine.load_patch_json(operation["patch_file"]))
            folder = self.source / ui["folders"][0] / ui["subfolders"][0]
            folder.mkdir(parents=True)
            sizes = engine.calculate_required_source_sizes(game)
            for name in ui["required"]:
                with (folder / name).open("wb") as file:
                    file.truncate(sizes.get(name, 1))
            expected[ui["id"]] = str(folder)
        matches = [e["detection"] for e in self.invoke("scan") if "detection" in e]
        self.assertEqual({d["game_id"]: d["source_folder"] for d in matches if d["found"]}, expected)
        self.assertEqual(len(expected), 30)
        self.assertFalse(list(self.target.iterdir()))
        # Each dummy source must enter its real converter, then fail validation.
        # These sparse files contain no game data.
        batch = self.extraction_report("all")
        outcomes = {item["game_id"]: item for item in batch["outcomes"]}
        self.assertEqual(set(outcomes), set(expected))
        for module in self.modules:
            game = module.game
            result = outcomes[game["id"]]
            self.assertEqual(result["status"], "FAILED", result)
            log = Path(result["log_path"]).read_text()
            self.assertNotIn("Unsupported operation", log)
            self.assertNotIn("No output-producing operation", log)
            if game["files"]:
                for entry in game["files"]:
                    self.assertIn("File: " + entry["output_name"], log)
            else:
                self.assertIn("Custom converter: RUN", log)

    def test_short_and_padded_audio_sources(self):
        for game_id, kib in (("crsword", 128), ("lresort", 128), ("maglord", 256)):
            module = engine.find_module_by_id(self.modules, game_id)
            g = module.game
            folder = self.source / g["search_folder_names"][0]
            folder.mkdir()
            sizes = engine.calculate_required_source_sizes(g)
            for name in g["required_source_files"]:
                with (folder / name).open("wb") as file:
                    file.truncate(sizes.get(name, 1))
            op = next(op for entry in g["files"] for op in entry["operations"]
                      if op["type"] == "conditional_slice")
            data = b"x" * (kib * 1024)
            for prefix in (b"", bytes(65536)):
                (folder / "m1.bin").write_bytes(prefix + data)
                self.assertTrue(engine.detect_game_source(module, [folder]).found)
                self.assertEqual(engine.run_conditional_slice_operation(folder, op, []), data)
            (folder / "m1.bin").write_bytes(data + b"x")
            self.assertEqual(engine.detect_game_source(module, [folder]).found, game_id == "maglord")

    def test_standalone_converters_preserve_destination_on_invalid_input(self):
        for game in (e["game"] for e in self.invoke("library") if e["game"]["direct"]):
            with self.subTest(game=game["id"]):
                output = self.target / "previous.zip"
                output.write_bytes(b"original")
                err = self.invoke("convert", game["id"], output, expect_error=True)
                self.assertIn("Missing required", err)
                self.assertEqual(output.read_bytes(), b"original")

    def test_bios_with_and_without_master(self):
        (self.source / "sp_4s.bin").write_bytes(b"synthetic extra")
        master = self.target / "master"
        for name, optional in (("local", ""), ("other", master)):
            dest = self.target / name
            event = self.invoke("bios", destination=dest, master=optional)[-1]
            self.assertEqual(event["reveal"], str(dest))
            self.assertEqual(master.exists(), bool(optional))
            for location in [dest] + ([master] if optional else []):
                self.assertFalse((location / "neogeo.zip").exists())
                with zipfile.ZipFile(location / "neogeo_with_non_standard_extra_bios.zip") as archive:
                    self.assertIn("sp_4s.bin", archive.namelist())

    def test_shared_bios_uses_main_folders(self):
        original = self.source / "sp_4s.bin"
        original.write_bytes(b"sample")
        unrelated = self.target / "neogeo.zip"
        unrelated.write_bytes(b"keep")
        shared = self.target / "extracted_bios"
        shared.mkdir()
        existing = shared / "neogeo.zip"
        existing.write_bytes(b"also keep")
        for _ in range(2):
            event = self.invoke("biosShared")[-1]
            self.assertEqual(Path(event["reveal"]), shared)
            self.assertEqual(original.read_bytes(), b"sample")
            self.assertEqual(unrelated.read_bytes(), b"keep")
            self.assertEqual(existing.read_bytes(), b"also keep")
            self.assertFalse(list(self.target.glob(".bios-*")))
            with zipfile.ZipFile(shared / "neogeo_with_non_standard_extra_bios.zip") as archive:
                self.assertEqual(archive.read("sp_4s.bin"), b"sample")
        self.assertIn("read-only", self.invoke("biosShared", destination=self.source, expect_error=True))
        absent = self.target / "absent"
        self.assertIn("save folder", self.invoke("biosShared", destination=absent, expect_error=True))
        self.assertFalse(absent.exists())

    def test_batch_bios_switch(self):
        folder = self.make_fixture()
        (folder / "sp_4s.bin").write_bytes(b"loose extra")
        bundled = self.source / "Bundled"
        bundled.mkdir()
        for name in ("neogeo.zip", "game.zip", "neogeo_with_non_standard_extra_bios.zip"):
            with zipfile.ZipFile(bundled / name, "w") as archive:
                archive.writestr("test", b"sample")
        only = self.source / "BIOS only"
        only.mkdir()
        shutil.copyfile(bundled / "neogeo.zip", only / "neogeo.zip")
        games = self.target / "extracted_neogeo_games"
        shared = self.target / "extracted_bios"
        events = self.invoke("all", options=("--cancellable", "--no-bios"))
        self.assertEqual([e["copied"]["names"] for e in events if "copied" in e], [["game"]])
        self.assertTrue((games / "Fixture/fixture.zip").is_file())
        self.assertTrue((games / "Bundled/game.zip").is_file())
        self.assertFalse((games / "BIOS only").exists())
        self.assertFalse(shared.exists())
        self.assertFalse(list(games.rglob("bios")))
        self.assertFalse(list(games.rglob("neogeo*.zip")))
        self.assertIn("BIOS collection: OFF", (games / "Fixture/Fixture extraction log.txt").read_text())
        self.invoke("all")
        self.assertTrue((games / "Bundled/bios/neogeo.zip").is_file())
        self.assertTrue((games / "BIOS only/bios/neogeo.zip").is_file())
        for location in (games / "Fixture/bios", shared):
            self.assertTrue((location / "neogeo_with_non_standard_extra_bios.zip").is_file())
        self.assertEqual((folder / "sp_4s.bin").read_bytes(), b"loose extra")

    def test_detected_only_collection(self):
        module = engine.find_module_by_id(self.modules, "mslug_dotemu")
        game = module.game
        folder = self.source / "Vendor" / "mslug"
        folder.mkdir(parents=True)
        sizes = engine.calculate_required_source_sizes(game)
        for name in game["required_source_files"]:
            with (folder / name).open("wb") as file:
                file.truncate(sizes.get(name, 1))
        for path in (folder / "neogeo.zip", folder / "mslug.zip", folder.parent / "other.zip"):
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("sample", b"fixture")
        preview = self.invoke("preview")[0]
        self.assertEqual(len(preview["inventory"]), 3)
        rows = preview["detectedInventory"]
        self.assertEqual(len(rows), 2)
        copied = self.invoke("collectDetected")[0]["copied"]
        self.assertEqual(copied["count"], 2)
        self.assertTrue(Path(copied["folder"]).is_dir())
        for row in rows:
            self.assertTrue((Path(row["destination"]) / Path(row["path"]).name).is_file())
        self.assertFalse(list(self.target.rglob("other.zip")))

    def test_collection_does_not_apply_external_drive_flags(self):
        game = self.source / "Fatal Fury Special"
        game.mkdir()
        for filename, entry in (("fatfursp.zip", "sample"), ("neogeo.zip", "sp_4s.bin")):
            with zipfile.ZipFile(game / filename, "w") as archive:
                archive.writestr(entry, b"fixture")
        with patch.object(engine, "OUTPUT_DIR", self.target), \
             patch.object(engine, "MASTER_BIOS_DIR", self.target / "master"), \
             patch.object(shutil, "copystat", side_effect=PermissionError(1, "Operation not permitted")):
            result = engine.collect_existing_zips_from_folder(game, game.name)
        self.assertEqual(result.copied_count, 2)
        self.assertEqual((result.output_folder / "fatfursp.zip").read_bytes(),
                         (game / "fatfursp.zip").read_bytes())
        extra = self.target / "master/non_standard_extra_bios/unzipped/sp_4s.bin"
        self.assertEqual(extra.read_bytes(), b"fixture")

    def test_zip_review_and_collection(self):
        for relative in ("A/sub/neogeo.zip", "A/mslug.ZIP", "A/manual.zip", "B/mslug2.zip", "mslug3.zip"):
            path = self.source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("test", b"example")
        rows = self.invoke("preview")[0]["inventory"]
        self.assertEqual(rows, self.invoke("scan")[0]["inventory"])
        self.assertEqual(sum(bool(row["destination"]) for row in rows), 3)
        self.assertFalse(list(self.target.iterdir()))
        copied = self.invoke("collect")[0]["copied"]
        self.assertEqual((copied["title"], copied["count"]), ("A", 3))
        self.assertCountEqual(copied["names"], ["mslug", "neogeo", "manual"])
        self.assertTrue(Path(copied["folder"]).is_dir())
        self.assertFalse(list(self.target.rglob("mslug[23].zip")))
        for row in rows:
            if row["destination"] and row["kind"] != "BIOS":
                path = Path(row["path"])
                self.assertEqual((Path(row["destination"]) / path.name).read_bytes(), path.read_bytes())

    def test_cancel_during_conversion_preserves_files_and_allows_retry(self):
        source = self.source / "Fixture"
        source.mkdir()
        (source / "input").write_bytes(b"raw")
        previous = self.target / "extracted_neogeo_games/Fixture/fixture.zip"
        previous.parent.mkdir(parents=True)
        previous.write_bytes(b"previous")
        game = dict(id="fixture", title="Fixture", mame_set="fixture",
                    search_folder_names=["Fixture"], required_source_files=["input"],
                    outputs=[dict(zip_name="fixture.zip", files=[])], files=[])
        # Simulate a converter that opens an archive before it finishes building.
        module = self.tool / "project_files/game_modules/000_fixture.py"
        module.write_text("GAME = " + repr(game) + """
import time
def run_custom_converter(*, source_folder, output_folder, **kwargs):
    path = output_folder / "fixture.zip"
    path.write_bytes(b"partial")
    if (source_folder / "input").read_bytes() == b"raw":
        print("Ready for cancellation", flush=True)
        for _ in range(1000):
            time.sleep(.01)
    path.write_bytes(b"complete")
""")
        for action in ("one", "all"):
            use_pipe = sys.platform == "win32" or action == "all"
            options = ["--cancel-pipe"] if use_pipe else []
            with self.subTest(action=action), subprocess.Popen(
                [sys.executable, "-B", "-u", self.tool / "desktop.py", action, self.source,
                 "fixture", self.target, "", self.source, "--cancellable", *options],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=self.tool,
            ) as worker:
                for line in worker.stdout:
                    if line.strip() == "Ready for cancellation":
                        if use_pipe:
                            worker.stdin.write("C")
                            worker.stdin.flush()
                        else:
                            worker.send_signal(signal.SIGINT)
                        break
                else:
                    self.fail("The test converter never started")
                output, _ = worker.communicate(timeout=5)
                self.assertEqual(worker.returncode, 0, output)
                self.assertIn('@desktop {"cancelled": true}', output)
                self.assertNotIn('"started"', output)
                self.assertNotIn('"FAILED"', output)
                self.assertEqual(previous.read_bytes(), b"previous")
                self.assertFalse(list(previous.parent.parent.glob(".building-*")))
                self.assertEqual((source / "input").read_bytes(), b"raw")
        (source / "input").write_bytes(b"retry")
        self.assertEqual(self.extraction_report("one", "fixture")["outcomes"][0]["status"], "SUCCESS")
        self.assertEqual(previous.read_bytes(), b"complete")

    def test_cancel_between_zip_folders(self):
        for title in ("A", "B"):
            folder = self.source / title
            folder.mkdir()
            for name in ("neogeo.zip", "game.zip"):
                with zipfile.ZipFile(folder / name, "w") as archive:
                    archive.writestr("sample", b"dummy")
        cancel = engine.Cancellation()
        copied = []
        def stop_after_first(result):
            copied.append(result.title)
            cancel.request()

        with patch.multiple(engine, SCAN_ROOT=self.source, OUTPUT_DIR=self.target,
                            MASTER_BIOS_DIR=self.target / "bios", collect_neogeo_bios=None):
            with self.assertRaises(engine.Cancelled):
                engine.collect_existing_zips_from_all_folders(on_copy=stop_after_first, cancel=cancel)
        self.assertEqual(len(copied), 1)
        self.assertEqual(len(list(self.target.rglob("game.zip"))), 1)
        self.assertEqual(len(list(self.source.rglob("game.zip"))), 2)

    def make_fixture(self):
        # A tiny fixture exercises real checksums, ZIP writing and failure handling.
        data = b"test"
        folder = self.source / "Fixture"
        folder.mkdir()
        (folder / "input").write_bytes(data)
        game = dict(id="fixture", title="Fixture", mame_set="fixture", search_folder_names=["Fixture"],
                    required_source_files=["input"], outputs=[dict(zip_name="fixture.zip", files=["test.bin"])],
                    files=[dict(output_name="test.bin", size=len(data), crc32=engine.crc32_hex(data),
                                sha1=engine.sha1_hex(data), operations=[dict(type="slice", source_file="input",
                                                                          offset=0, size=len(data))])])
        (self.tool / "project_files/game_modules/fixture.py").write_text("GAME = " + repr(game))
        return folder

    def test_single_batch_and_logs(self):
        folder = self.make_fixture()
        data = (folder / "input").read_bytes()
        first = self.extraction_report("one", "fixture")
        self.assertEqual(first["outcomes"][0]["status"], "SUCCESS")
        self.assertTrue(Path(first["report"]).is_file())
        with zipfile.ZipFile(self.target / "extracted_neogeo_games/Fixture/fixture.zip") as archive:
            self.assertEqual(archive.read("test.bin"), data)
        batch = self.extraction_report("all")
        self.assertEqual(len(batch["outcomes"]), 31)
        self.assertTrue(Path(batch["report"]).is_file())
        self.assertTrue(Path(batch["report"]).is_relative_to(self.target / "project_files/logs"))
        for name in ("temp", "backups", "failed", "logs", "tools"):
            self.assertFalse((self.tool / "project_files" / name).exists())
        backups = self.target / "project_files/backups"
        self.assertEqual(len(list(backups.rglob("fixture.zip"))), 1)
        (folder / "input").write_bytes(b"bad!")
        failed_batch = self.extraction_report("all")
        self.assertIn("1 failed", failed_batch["completed"])
        for path in backups.rglob("fixture.zip"):
            with zipfile.ZipFile(path) as archive:
                self.assertEqual(archive.read("test.bin"), data)
        self.assertEqual(len(list(backups.rglob("fixture.zip"))), 2)
        (folder / "input").write_bytes(data)
        self.invoke("one", "fixture")
        (folder / "input").write_bytes(b"bad!")
        last = self.extraction_report("one", "fixture")
        self.assertEqual(last["outcomes"][0]["status"], "FAILED")
        self.assertIn("CRC32: FAIL", Path(last["report"]).read_text())
        self.assertEqual(len(list(backups.rglob("fixture.zip"))), 3)


if __name__ == "__main__":
    unittest.main()
