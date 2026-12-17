// Runs the macOS updater from the command line for tests/test_update_mac.py.
import Foundation

@main struct Harness {
    @MainActor static func main() async throws {
        let args = CommandLine.arguments
        if args[1] == "reopen" {
            try reopen(URL(fileURLWithPath:args[2]), after:ProcessInfo.processInfo.processIdentifier)
            return
        }
        let updater = Updater(base:args[1], key:args[2], version:args[3], app:URL(fileURLWithPath:args[4]))
        await updater.check(asked:true)
        if case .available(let release) = updater.stage {
            print("available", release.version)
            await updater.download()
        }
        if case .ready(_, let image) = updater.stage {
            print("ready")
            if args.count > 5 { try Data("changed".utf8).write(to:image) }
            if await updater.install() { print("installed") }
            print(FileManager.default.fileExists(atPath:image.path) ? "leftover" : "clean")
        }
        if let notice = updater.notice { print("notice:", notice.title, "/", notice.message) }
    }
}
