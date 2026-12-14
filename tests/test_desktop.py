"""Run with Python 3.13 -B -m unittest discover -s tests. No game data needed."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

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

    def invoke(self, action, game="", destination=None, master="", expect_error=False):
        result = subprocess.run([sys.executable, "-B", self.tool / "desktop.py", action,
                                 self.source, game, destination or self.target, master],
                                text=True, capture_output=True, cwd=self.tool)
        if expect_error:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return [json.loads(line[9:]) for line in result.stdout.splitlines()
                if line.startswith("@desktop ")]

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
        batch = self.invoke("all")[0]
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
        self.invoke("collectDetected")
        for row in rows:
            self.assertTrue((Path(row["destination"]) / Path(row["path"]).name).is_file())
        self.assertFalse(list(self.target.rglob("other.zip")))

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
        self.invoke("collect")
        self.assertFalse(list(self.target.rglob("mslug[23].zip")))
        for row in rows:
            if row["destination"] and row["kind"] != "BIOS":
                path = Path(row["path"])
                self.assertEqual((Path(row["destination"]) / path.name).read_bytes(), path.read_bytes())

    def test_single_batch_and_logs(self):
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
        first = self.invoke("one", "fixture")[0]
        self.assertEqual(first["outcomes"][0]["status"], "SUCCESS")
        self.assertTrue(Path(first["report"]).is_file())
        with zipfile.ZipFile(self.target / "extracted_neogeo_games/Fixture/fixture.zip") as archive:
            self.assertEqual(archive.read("test.bin"), data)
        batch = self.invoke("all")[0]
        self.assertEqual(len(batch["outcomes"]), 31)
        self.assertTrue(Path(batch["report"]).is_file())
        (folder / "input").write_bytes(b"bad!")
        last = self.invoke("one", "fixture")[0]
        self.assertEqual(last["outcomes"][0]["status"], "FAILED")
        self.assertIn("CRC32: FAIL", Path(last["report"]).read_text())
        self.assertTrue(list((self.tool / "project_files/backups").rglob("fixture.zip")))


if __name__ == "__main__":
    unittest.main()
