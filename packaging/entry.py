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
        settings.setValue("checkUpdates", False)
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


def test_update(new, marker):
    """Replace this app with a local file through a throwaway signed release, then restart it."""
    import os
    import tempfile
    import time
    from pathlib import Path
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from PySide6.QtNetwork import QSslSocket
    from PySide6.QtWidgets import QApplication
    from fake_release import FakeRelease
    from ng_update import PLATFORM, Updater

    app = QApplication(sys.argv)
    if not QSslSocket.supportsSsl():
        return 10  # Real updates need HTTPS.
    data = Path(new).read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        web = FakeRelease(tmp, PLATFORM)
        updater = Updater(base=web.base, key=web.key, version="1.0.0")
        if not updater.target:
            return 11
        before = updater.target.read_bytes()
        events = []
        updater.checked.connect(lambda release: events.append(bool(release)))
        updater.ready.connect(lambda: events.append("ready"))
        updater.failed.connect(lambda text: events.append("failed"))

        def step(action):
            events.clear()
            action()
            deadline = time.monotonic() + 60
            while not events and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(.005)
            return events[-1:]

        web.publish("2.0.0", data, private=Ed25519PrivateKey.generate())
        if step(updater.check) != ["failed"]:
            return 12
        web.publish("2.0.0", data).write_bytes(b"x" * len(data))
        if step(updater.check) != [True] or step(updater.download) != ["failed"]:
            return 13
        if updater.target.read_bytes() != before:
            return 14
        web.publish("2.0.0", data)
        if step(updater.check) != [True] or step(updater.download) != ["ready"]:
            return 15
        updater.install()
        web.close()
    started = updater.restart(["--test-restarted", marker])
    sys.stdout and sys.stdout.flush()
    os._exit(0 if started else 16)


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
    elif sys.argv[1:2] == ["--test-update"]:
        sys.exit(test_update(*sys.argv[2:]))
    elif sys.argv[1:2] == ["--test-restarted"]:
        import ng_ui  # Proves that the replaced file can load its own modules.
        with open(sys.argv[2], "w") as stream:
            stream.write(ng_ui.VERSION)
    else:
        from ng_ui import main
        main()
