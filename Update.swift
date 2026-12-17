// Signed updates for the macOS app. ng_update.py does the same job on Windows and Linux.
import AppKit
import CryptoKit
import Foundation

struct Notice: Identifiable {
    let id = UUID()
    let title: String
    let message: String
    init(_ title: String, _ message: String) {
        self.title = title
        self.message = message
    }
}

struct UpdateProblem: LocalizedError {
    let text: String
    init(_ text: String) { self.text = text }
    var errorDescription: String? { text }
}

struct Release: Equatable {
    let version, name, sha256: String
    let size: Int
}

private struct Envelope: Decodable { let payload, signature: String }
private struct Payload: Decodable {
    struct File: Decodable { let name: String; let size: Int; let sha256: String }
    let app, version: String
    let files: [String: File]
}

func versionKey(_ text: String) -> [Int]? {
    guard text.range(of:#"^[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}\z"#, options:.regularExpression) != nil else { return nil }
    return text.split(separator:".").compactMap { Int($0) }
}

func isNewer(_ version: String, than current: String) -> Bool {
    guard let new = versionKey(version), let old = versionKey(current) else { return false }
    return old.lexicographicallyPrecedes(new)
}

/// Check the signature first, then return the download for this Mac.
func readManifest(_ raw: Data, key: String) throws -> Release {
    guard let envelope = try? JSONDecoder().decode(Envelope.self, from:raw),
          let signature = Data(base64Encoded:envelope.signature),
          let keyData = Data(base64Encoded:key),
          let publicKey = try? Curve25519.Signing.PublicKey(rawRepresentation:keyData) else {
        throw UpdateProblem("The update information couldn’t be read.")
    }
    let payload = Data(envelope.payload.utf8)
    guard publicKey.isValidSignature(signature, for:payload) else {
        throw UpdateProblem("The update isn’t signed with the key for this app.")
    }
    guard let data = try? JSONDecoder().decode(Payload.self, from:payload),
          data.app == "neogeo-rom-extractor", versionKey(data.version) != nil,
          let file = data.files["macos-arm64"],
          file.name.range(of:#"^[A-Za-z0-9][A-Za-z0-9._-]{0,150}\z"#, options:.regularExpression) != nil,
          file.size > 0, file.size <= 1 << 30,
          file.sha256.range(of:#"^[0-9a-f]{64}\z"#, options:.regularExpression) != nil else {
        throw UpdateProblem("This update has no valid download for your Mac.")
    }
    return Release(version:data.version, name:file.name, sha256:file.sha256, size:file.size)
}

func checkFile(_ url: URL, _ release: Release) throws {
    let handle = try FileHandle(forReadingFrom:url)
    defer { try? handle.close() }
    var hash = SHA256()
    while let part = try handle.read(upToCount:1 << 20), !part.isEmpty { hash.update(data:part) }
    guard hash.finalize().map({ String(format:"%02x", $0) }).joined() == release.sha256 else {
        throw UpdateProblem("The download doesn’t match the signed release, so it wasn’t installed.")
    }
}

@discardableResult private func tool(_ path: String, _ arguments: String...) throws -> Int32 {
    let process = Process()
    process.executableURL = URL(fileURLWithPath:path)
    process.arguments = arguments
    process.standardOutput = FileHandle.nullDevice
    process.standardError = FileHandle.nullDevice
    try process.run()
    process.waitUntilExit()
    return process.terminationStatus
}

/// Copy the app out of the checked disk image, then swap it in. The old app stays if anything fails.
func replaceApp(_ app: URL, from image: URL, release: Release) throws {
    try checkFile(image, release)
    let fm = FileManager.default
    let work = try fm.url(for:.itemReplacementDirectory, in:.userDomainMask, appropriateFor:app, create:true)
    defer { try? fm.removeItem(at:work) }
    let mount = work.appendingPathComponent("image", isDirectory:true)
    try fm.createDirectory(at:mount, withIntermediateDirectories:true)
    guard try tool("/usr/bin/hdiutil", "attach", "-readonly", "-nobrowse", "-noautoopen",
                   "-mountpoint", mount.path, image.path) == 0 else {
        throw UpdateProblem("The update’s disk image couldn’t be opened.")
    }
    let staged = work.appendingPathComponent("New.app", isDirectory:true)
    let copied = try? tool("/usr/bin/ditto", mount.appendingPathComponent("Neo Geo Extractor.app").path, staged.path)
    if (try? tool("/usr/bin/hdiutil", "detach", mount.path)) != 0 {
        _ = try? tool("/usr/bin/hdiutil", "detach", "-force", mount.path)
    }
    let info = NSDictionary(contentsOf:staged.appendingPathComponent("Contents/Info.plist"))
    guard copied == 0, info?["CFBundleIdentifier"] as? String == "local.neogeo.extractor",
          info?["CFBundleShortVersionString"] as? String == release.version,
          try tool("/usr/bin/codesign", "--verify", "--strict", "--deep", staged.path) == 0 else {
        throw UpdateProblem("The app inside the update is damaged, so it wasn’t installed.")
    }
    do {
        _ = try fm.replaceItemAt(app, withItemAt:staged)
    } catch {
        throw UpdateProblem("Couldn’t replace the app: \(error.localizedDescription) Your current version is unchanged.")
    }
}

/// Open the app again once this copy has quit.
func reopen(_ app: URL, after pid: Int32) throws {
    let process = Process()
    process.executableURL = URL(fileURLWithPath:"/bin/sh")
    process.arguments = ["-c", #"while /bin/kill -0 "$1" 2>/dev/null; do /bin/sleep 0.2; done; exec /usr/bin/open "$2""#,
                         "sh", String(pid), app.path]
    process.standardInput = FileHandle.nullDevice
    process.standardOutput = FileHandle.nullDevice
    process.standardError = FileHandle.nullDevice
    try process.run()
}

private final class Watcher: NSObject, URLSessionTaskDelegate {
    let limit: Int64
    let report: @Sendable (Int64) -> Void
    private var observation: NSKeyValueObservation?
    init(limit: Int, report: @escaping @Sendable (Int64) -> Void) {
        self.limit = Int64(limit)
        self.report = report
    }
    func urlSession(_ session: URLSession, didCreateTask task: URLSessionTask) {
        observation = task.observe(\.countOfBytesReceived) { [limit, report] task, _ in
            if task.countOfBytesReceived > limit { task.cancel() } else { report(task.countOfBytesReceived) }
        }
    }
}

@MainActor final class Updater: ObservableObject {
    enum Stage: Equatable {
        case idle, checking, available(Release), downloading(Release, Int), ready(Release, URL), installing(Release)
    }
    nonisolated static let releases = "https://github.com/DrRetroMod/neogeo-rom-extractor/releases"

    @Published var stage = Stage.idle
    @Published var hidden = false
    @Published var notice: Notice?
    let base, key, version: String
    let app: URL

    init(base: String = Updater.releases, key: String? = nil, version: String? = nil, app: URL = Bundle.main.bundleURL) {
        let info = Bundle.main.infoDictionary
        self.base = base
        self.key = key ?? info?["NGUpdateKey"] as? String ?? ""
        self.version = version ?? info?["CFBundleShortVersionString"] as? String ?? "0.0.0"
        self.app = app
    }

    /// macOS runs quarantined apps from a temporary read-only copy until they are moved.
    var canInstall: Bool {
        !app.path.contains("/AppTranslocation/") &&
            FileManager.default.isWritableFile(atPath:app.path) &&
            FileManager.default.isWritableFile(atPath:app.deletingLastPathComponent().path)
    }

    private func fetch(_ path: String, limit: Int, report: @escaping @Sendable (Int64) -> Void = { _ in }) async throws -> (URL, Int) {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 30
        configuration.httpAdditionalHeaders = ["User-Agent": "NeoGeoROMExtractor"]
        let session = URLSession(configuration:configuration)
        defer { session.finishTasksAndInvalidate() }
        do {
            let (file, response) = try await session.download(from:URL(string:base + path)!,
                                                              delegate:Watcher(limit:limit, report:report))
            let size = try file.resourceValues(forKeys:[.fileSizeKey]).fileSize ?? 0
            guard size <= limit else { throw UpdateProblem("The update was larger than expected, so it was stopped.") }
            return (file, (response as? HTTPURLResponse)?.statusCode ?? 0)
        } catch let error as URLError {
            throw UpdateProblem(error.code == .cancelled ? "The update was larger than expected, so it was stopped." :
                                    "Couldn’t reach GitHub. Check your connection and try again.")
        }
    }

    func check(asked: Bool) async {
        switch stage {
        case .idle, .available: break
        default: hidden = false; return
        }
        if key.isEmpty {
            if asked { openRelease() }
            return
        }
        let before = stage
        stage = .checking
        do {
            let (file, status) = try await fetch("/latest/download/update.json", limit:64 * 1024)
            defer { try? FileManager.default.removeItem(at:file) }
            var found: Release?
            if status != 404 {  // Releases before signed updates have no update.json.
                guard status == 200 else { throw UpdateProblem("GitHub couldn’t provide the update information. Try again later.") }
                let release = try readManifest(Data(contentsOf:file), key:key)
                // Never go back: an old signed release must not replace a newer app.
                if isNewer(release.version, than:version) { found = release }
            }
            stage = found.map { .available($0) } ?? .idle
            hidden = false
            if asked && found == nil { notice = Notice("You’re up to date", "Version \(version) is the latest version.") }
        } catch {
            stage = before
            // A failed automatic check stays quiet, for example when the Mac is offline.
            if asked { notice = Notice("Couldn’t update", error.localizedDescription) }
        }
    }

    func download() async {
        guard case .available(let release) = stage else { return }
        guard canInstall else {
            notice = Notice("Move the app first", "Drag Neo Geo Extractor to Applications, open it from there and try again. You can also download the update yourself.")
            return
        }
        stage = .downloading(release, 0)
        do {
            let (file, status) = try await fetch("/download/v\(release.version)/\(release.name)", limit:release.size) { got in
                let percent = Int(got * 100 / Int64(release.size))
                Task { @MainActor in
                    if case .downloading(_, let shown) = self.stage, percent > shown {
                        self.stage = .downloading(release, percent)
                    }
                }
            }
            // The .dmg ending tells hdiutil what kind of file this is.
            let image = FileManager.default.temporaryDirectory.appendingPathComponent("neogeo-update-\(UUID().uuidString).dmg")
            try FileManager.default.moveItem(at:file, to:image)
            do {
                guard status == 200 else { throw UpdateProblem("GitHub couldn’t provide the update. Try again later.") }
                try await Task.detached { try checkFile(image, release) }.value
            } catch {
                try? FileManager.default.removeItem(at:image)
                throw error
            }
            stage = .ready(release, image)
            hidden = false
        } catch {
            stage = .available(release)
            notice = Notice("Couldn’t update", error.localizedDescription)
        }
    }

    /// Returns true once the new app is in place.
    func install() async -> Bool {
        guard case .ready(let release, let image) = stage else { return false }
        stage = .installing(release)
        let app = app
        defer { try? FileManager.default.removeItem(at:image) }
        do {
            try await Task.detached { try replaceApp(app, from:image, release:release) }.value
            return true
        } catch {
            stage = .available(release)
            notice = Notice("Couldn’t update", error.localizedDescription)
            return false
        }
    }

    func installAndReopen() async {
        guard await install() else { return }
        do {
            try reopen(app, after:ProcessInfo.processInfo.processIdentifier)
            NSApp.terminate(nil)
        } catch {
            notice = Notice("Update installed", "Quit the app and open it again to use the new version.")
        }
    }

    func openRelease() {
        var page = "/latest"
        switch stage {
        case .available(let release), .ready(let release, _): page = "/tag/v" + release.version
        default: break
        }
        NSWorkspace.shared.open(URL(string:Updater.releases + page)!)
    }
}
