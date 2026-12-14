"""Entry point shared by the single-file Windows and Linux downloads."""
import sys

sys.dont_write_bytecode = True


def self_test():
    """Exercise the installed Qt app and child process with disposable data."""
    import tempfile
    import time
    import zipfile
    from pathlib import Path
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    from ng_ui import Extractor, theme

    app = QApplication(sys.argv)
    theme(app)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        games = base / "Games é"
        save = base / "Save here"
        sample = games / "Sample"
        sample.mkdir(parents=True)
        save.mkdir()
        for name in ("gpilots.zip", "neogeo.zip"):
            with zipfile.ZipFile(sample / name, "w") as z:
                z.writestr("test", b"example")
        settings = QSettings(str(base / "prefs.ini"), QSettings.IniFormat)
        settings.setValue("games", str(games))
        settings.setValue("save", str(save))
        window = Extractor(settings=settings)
        errors = []
        window.message = lambda *args: errors.append(args)
        window.show()

        def wait():
            deadline = time.monotonic() + 45
            app.processEvents()
            while window.action:
                app.processEvents()
                time.sleep(.01)
                if time.monotonic() >= deadline:
                    raise TimeoutError(window.status.text())
            if errors:
                raise RuntimeError(errors, window.log.toPlainText())

        wait()
        if len(window.games) != 30 or window.zip_count() != 2 or window.windowIcon().isNull():
            return 2
        if list(save.iterdir()):
            return 3
        window.run("collect")
        wait()
        dest = save / "extracted_neogeo_games/Sample/gpilots.zip"
        if dest.read_bytes() != (sample / "gpilots.zip").read_bytes():
            return 4
        if not (save / "project_files/logs").is_dir():
            return 5
        window.close()
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        del sys.argv[1]
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                stream.reconfigure(encoding="utf-8", line_buffering=True)
        from desktop import run_cli
        run_cli()
    elif sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    else:
        from ng_ui import main
        main()
