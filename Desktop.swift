import SwiftUI
import AppKit

let appFolder = Bundle.main.bundleURL.deletingLastPathComponent()
let bundledWorker = Bundle.main.resourceURL!.appendingPathComponent("Worker", isDirectory:true)
let home = FileManager.default.fileExists(atPath:bundledWorker.path) ? bundledWorker : appFolder
let arcadeOrange = Color(red: 1, green: 0.55, blue: 0.16)
let ink = Color(red: 0.065, green: 0.079, blue: 0.11)

struct Game: Decodable, Identifiable {
    let id, title, rom, file: String
    let required, folders, subfolders, outputs: [String]
    let notes: String
}
struct Outcome: Decodable {
    let game_id, status: String
    let log_path, reason: String?
}
struct Detection: Decodable {
    let game_id: String
    let found: Bool
    let archive, existing: String?
    var available: Bool { found || archive != nil }
    let reason, method, game_folder, source_folder: String?
}
struct Archive: Decodable, Identifiable {
    let path, kind: String
    let destination, reason: String?
    var id: String { path + "\n" + (destination ?? reason ?? "") }
}
struct CopiedFolder: Decodable {
    let title, folder: String
    let count: Int
    let names: [String]
}
struct Event: Decodable {
    let cancellable, cancelled: Bool?
    let started: String?
    let outcome: Outcome?
    let copied: CopiedFolder?
    let outcomes: [Outcome]?
    let completed, report, reveal: String?
    let inventory: [Archive]?
    let detectedInventory: [Archive]?
    let game: Game?
    let detection: Detection?
    let summary: String?
}

@MainActor final class AppDelegate: NSObject, NSApplicationDelegate {
    static weak var writer: Model?

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let writer = Self.writer else { return .terminateNow }
        let alert = NSAlert()
        alert.messageText = writer.cancelling ? "Cancellation in progress" : "Files are still being processed"
        alert.informativeText = "The app will finish any save in progress before quitting. Completed games and copied ZIPs will stay in the save folder."
        alert.addButton(withTitle:writer.cancelling ? "Stay open" : "Keep running")
        alert.addButton(withTitle:writer.cancelling || !writer.canCancel ? "Quit when finished" : "Cancel and Quit")
        if alert.runModal() == .alertSecondButtonReturn {
            guard Self.writer === writer else { return .terminateNow }
            writer.cancel(quit:true)
        }
        return .terminateCancel
    }
}

@MainActor final class Model: ObservableObject {
    @Published var games = [Game]()
    @Published var results = [String: Detection]()
    @Published var selected: String?
    @Published var log = ""
    @Published var busy = false
    @Published var canCancel = false
    @Published var cancelling = false
    private var quitAfterWork = false
    private var worker: Process?

    func cancel(quit: Bool = false) {
        guard busy else { return }
        if quit { quitAfterWork = true }
        guard canCancel, !cancelling else { return }
        cancelling = true
        // A request during startup waits for the worker's signal handler.
        if let worker, worker.isRunning { worker.interrupt() }
    }

    @Published var status = "Ready"
    @Published var folder = ""
    @Published var output = ""
    @Published var missingGames: String?
    @Published var missingSave: String?
    private var checkedLocations = false
    private let gamesKey = "chosenGamesDirectory"
    private let saveKey = "chosenSaveDirectory"
    @Published var notice: Notice?
    var configured: Bool { !folder.isEmpty && !output.isEmpty }
    var ready: Bool { configured && !busy && !summary.isEmpty }
    var extractable: Int { results.values.filter(\.found).count }
    @Published var summary = ""
    @Published var archives: [Archive] = []
    @Published var detectedArchives: [Archive] = []
    @Published var detectedOnly = false
    @Published var reviewing = false
    @Published var outcomes = [String: Outcome]()
    @Published var activeGame: String?
    @Published var batchRunning = false
    @Published var copiedFolders: [CopiedFolder] = []
    @Published var copiedNames = Set<String>()
    var copiedCount: Int { copiedFolders.reduce(0) { $0 + $1.count } }
    func copiedWithoutExtraction(_ game: Game) -> Bool {
        guard copiedNames.contains(game.rom.lowercased()) else { return false }
        if let outcome = outcomes[game.id] { return outcome.status == "NOT FOUND" }
        return !batchRunning || results[game.id]?.found != true
    }
    var activeTitle: String? { games.first { $0.id == activeGame }?.title }
    var progressLabel: String {
        let done = outcomes.values.filter { $0.status == "SUCCESS" }.count
        let failed = outcomes.values.filter { $0.status == "FAILED" }.count
        let skipped = outcomes.values.filter { $0.status == "NOT FOUND" }.count
        return "\(outcomes.count) of \(games.count) checked  ·  \(done) done  ·  \(failed) failed  ·  \(skipped) without raw files"
    }
    @Published var report: String?
    @Published var reveal: String?
    var reviewRows: [Archive] { detectedOnly ? detectedArchives : archives }
    var copyCount: Int { reviewRows.filter { $0.destination != nil }.count }
    var destination: URL { URL(fileURLWithPath: output) }

    func restoreLocations() {
        guard !checkedLocations else { return }
        checkedLocations = true
        let fm = FileManager.default
        func restore(_ key: String, saving: Bool) -> String {
            guard let path = UserDefaults.standard.string(forKey:key), !path.isEmpty else { return "" }
            var directory: ObjCBool = false
            guard fm.fileExists(atPath:path, isDirectory:&directory), directory.boolValue,
                  fm.isExecutableFile(atPath:path),
                  saving ? fm.isWritableFile(atPath:path) : fm.isReadableFile(atPath:path) else {
                if saving { missingSave = path } else { missingGames = path }
                return ""
            }
            return path
        }
        folder = restore(gamesKey, saving:false)
        output = restore(saveKey, saving:true)
        if configured { run("library") }
    }

    func choose(outputMode: Bool = false) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = outputMode
        let current = outputMode ? output : folder
        if !current.isEmpty { panel.directoryURL = URL(fileURLWithPath: current) }
        panel.prompt = outputMode ? "Use save folder" : "Use games folder"
        panel.message = outputMode
            ? "Choose a location outside your games folder for extracted ROMs and BIOS files."
            : "Choose an installed game or the folder containing your Neo Geo games. The app treats this folder and its subfolders as read-only."
        if panel.runModal() == .OK, let url = panel.url {
            setFolder(url, outputMode:outputMode)
        }
    }

    func setFolder(_ url: URL, outputMode: Bool) {
        guard !busy else { return }
        if outputMode {
            output = url.path
            missingSave = nil
        } else {
            folder = url.path
            missingGames = nil
        }
        UserDefaults.standard.set(url.path, forKey:outputMode ? saveKey : gamesKey)
        summary = ""
        if configured { run(games.isEmpty ? "library" : "scan") }
    }

    func run(_ action: String, source: String? = nil, gameID: String? = nil,
             target: String? = nil, master: String = "", includeBIOS: Bool = true) {
        guard !busy, configured else { return }
        guard action == "library" || action == "scan" || ready else { return }
        let id = gameID ?? selected ?? ""
        if action == "one" && results[id]?.found != true { return }
        if action == "all" && extractable == 0 { return }
        if action == "bios" {
            guard let source, !source.isEmpty, let target, !target.isEmpty else { return }
        }
        busy = true
        batchRunning = action == "all"
        canCancel = ["one","all","bios","biosShared","collect","collectDetected"].contains(action)
        if canCancel { AppDelegate.writer = self }
        log = ""
        report = nil
        reveal = nil
        if action == "scan" { results.removeAll(); summary = ""; archives = [] }
        if action == "preview" { detectedOnly = false }
        if ["all", "collect", "collectDetected", "scan"].contains(action) {
            outcomes.removeAll()
            copiedFolders.removeAll()
            copiedNames.removeAll()
        }
        if action == "one" { outcomes[id] = nil }
        status = ["bios":"Collecting BIOS", "biosShared":"Collecting BIOS", "preview":"Checking ZIPs", "library":"Loading modules", "scan":"Scanning", "one":"Extracting game",
                  "all":"Checking for existing ZIPs", "collect":"Copying existing ZIPs",
                  "collectDetected":"Copying detected games’ ZIPs", "paths":"Loading paths"][action]!
        Task {
            var startScan = false
            defer {
                if let interrupted = activeGame {
                    outcomes[interrupted] = Outcome(game_id:interrupted, status:"FAILED",
                        log_path:nil, reason:"Processing stopped before completion. See Activity for details.")
                }
                activeGame = nil
                batchRunning = false
                if AppDelegate.writer === self { AppDelegate.writer = nil }
                worker = nil
                canCancel = false
                cancelling = false
                busy = false
                if quitAfterWork {
                    quitAfterWork = false
                    DispatchQueue.main.async { NSApp.terminate(nil) }
                } else if startScan { run("scan") }
            }
            let process = Process()
            let pipe = Pipe()
            process.standardOutput = pipe
            process.standardError = pipe
            let runtime = home.appendingPathComponent("runtime/bin/python3.13")
            process.executableURL = FileManager.default.isExecutableFile(atPath:runtime.path)
                ? runtime : URL(fileURLWithPath:"/Library/Frameworks/Python.framework/Versions/3.13/bin/python3")
            process.arguments = ["-E","-s","-X","utf8","-B","-u",home.appendingPathComponent("desktop.py").path,
                                 action,source ?? folder,id,target ?? output,master,folder]
            if canCancel { process.arguments?.append("--cancellable") }
            if action == "all" && !includeBIOS { process.arguments?.append("--no-bios") }
            process.currentDirectoryURL = home
            var completed: String?
            var cancelled = false
            do {
                try process.run()
                try pipe.fileHandleForWriting.close()
                for try await line in pipe.fileHandleForReading.bytes.lines {
                    if line.hasPrefix("@desktop ") {
                        let event = try JSONDecoder().decode(Event.self, from: Data(line.dropFirst(9).utf8))
                        if let enabled = event.cancellable {
                            canCancel = enabled
                            worker = enabled ? process : nil
                            if enabled && cancelling && process.isRunning { process.interrupt() }
                        }
                        if event.cancelled == true {
                            if let id = activeGame {
                                outcomes[id] = Outcome(game_id:id, status:"CANCELLED", log_path:nil,
                                    reason:"Stopped before saving this game.")
                                activeGame = nil
                            }
                            cancelled = true
                            canCancel = false
                        }
                        if let copied = event.copied {
                            copiedFolders.append(copied)
                            copiedNames.formUnion(copied.names)
                            status = "Copied \(copiedCount) ZIPs · \(copied.title)"
                        }
                        if let id = event.started {
                            activeGame = id
                            status = "Processing \(activeTitle ?? id)"
                        }
                        if let result = event.outcome {
                            outcomes[result.game_id] = result
                            activeGame = nil
                            status = batchRunning ? "Checking next game" : "Refreshing library"
                        }
                        if let message = event.completed {
                            completed = message
                            status = "Refreshing library"
                            report = event.report
                            reveal = event.reveal
                            for item in event.outcomes ?? [] { outcomes[item.game_id] = item }
                        }
                        if let g = event.game {
                            games.append(g)
                            if selected == nil { selected = g.id }
                        }
                        if let rows = event.inventory { archives = rows }
                        if let rows = event.detectedInventory { detectedArchives = rows }
                        if let message = event.summary { summary = message }
                        if let d = event.detection { results[d.game_id] = d }
                    } else {
                        log += line + "\n"
                    }
                }
                process.waitUntilExit()
                if process.terminationStatus != 0 {
                    status = "Couldn’t finish"
                    if action != "bios" { summary = "" }
                    notice = Notice(status, (log.split(separator:"\n").last.map(String.init) ?? "Check the activity log.") +
                        (summary.isEmpty ? "\n\nCheck your folders and scan again." : ""))
                }
                else if cancelled {
                    status = "Cancelled · Completed files kept"
                    if action != "bios" {
                        summary = "Scan again to refresh the list of saved ZIPs."
                    }
                    return
                }
                else if action == "preview" {
                    status = "ZIP review complete"
                    reviewing = true
                }
                else if action == "library" {
                    if games.isEmpty {
                        status = "No game modules loaded"
                        notice = Notice(status, "Reinstall the app to restore the bundled game modules.")
                    } else { startScan = true }
                }
                else if let completed {
                    status = completed
                    if action == "one" || action == "all" {
                        let failed = outcomes.values.filter { $0.status == "FAILED" && (action == "all" || $0.game_id == id) }
                        if !failed.isEmpty {
                            notice = Notice("Extraction failed for \(failed.count) game\(failed.count == 1 ? "" : "s")",
                                (failed.first?.reason ?? "") + "\n\nOpen the log to review the files that failed. Check Folders → backups for earlier results.")
                        } else if action == "one", outcomes[id]?.status == "NOT FOUND" {
                            notice = Notice("Game files no longer available", "Check the games folder and scan again.")
                        }
                    }
                    if notice == nil && (log.contains("BIOS collection failed:") || log.contains("BIOS collection: skipped") || log.contains("Warning:")) {
                        notice = Notice("Check the BIOS results", "There were warnings during BIOS collection. Review Activity for details.")
                    }
                }
                else if action == "paths" { status = "Extractor paths" }
                else { status = log.split(separator: "\n").last.map(String.init) ?? "Done" }
                if action == "scan", process.terminationStatus == 0 {
                    status = "Scan complete"
                    if let match = games.first(where: { results[$0.id]?.available == true }) {
                        selected = match.id
                    } else {
                        selected = nil
                    }
                }
            } catch {
                status = "Error · See activity"
                log += error.localizedDescription
                notice = Notice("Couldn’t start the extractor", error.localizedDescription + "\n\nReinstall the app to restore its bundled runtime. Source builds need the Python 3.13 framework.")
            }
        }
    }
}

struct BIOSPanel: View {
    @ObservedObject var model: Model
    @Environment(\.dismiss) var dismiss
    @State private var source = ""
    @State private var game = ""
    @State private var master = ""
    @State private var custom = false
    @State private var updateMaster = false
    private var shared: String { model.destination.appendingPathComponent("extracted_bios").path }
    @State private var confirm = false

    func folder(_ title: String, _ path: Binding<String>, output: Bool) -> some View {
        HStack {
            Text(title).frame(width:100, alignment:.leading)
            Text(path.wrappedValue.isEmpty ? "Choose a folder" : path.wrappedValue)
                .foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle).help(path.wrappedValue)
            Spacer()
            Button("Choose…") {
                let panel = NSOpenPanel()
                panel.canChooseDirectories = true
                panel.canChooseFiles = false
                panel.canCreateDirectories = output
                let url = URL(fileURLWithPath: path.wrappedValue.isEmpty ? (output ? model.output : model.folder) : path.wrappedValue)
                panel.directoryURL = FileManager.default.fileExists(atPath:url.path) ? url : url.deletingLastPathComponent()
                if panel.runModal() == .OK, let selected = panel.url { path.wrappedValue = selected.path }
            }.accessibilityLabel("Choose \(title)")
        }
    }
    var body: some View {
        VStack(alignment:.leading, spacing:16) {
            Text("Collect loose BIOS files").font(.title2.bold())
            Text("Find loose BIOS files in your games and their subfolders. Use Copy ZIPs for a bundled neogeo.zip.")
            if custom {
                folder("Scan folder", $source, output:false)
                folder("Game BIOS", $game, output:true)
                Toggle("Also update the master BIOS collection", isOn:$updateMaster)
                if updateMaster { folder("Master BIOS", $master, output:true) }
                Text("Choose a dedicated game BIOS folder. Existing BIOS ZIPs there may be replaced or removed.").foregroundStyle(.secondary)
            } else {
                Grid(alignment:.leading, horizontalSpacing:14, verticalSpacing:10) {
                    GridRow { Text("Games folder").foregroundStyle(.secondary); Text(model.folder) }
                    GridRow { Text("Save folder").foregroundStyle(.secondary); Text(model.output) }
                }.textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
                Text("New files go into extracted_bios inside your save folder. Existing files with conflicting names are kept.")
                    .foregroundStyle(.secondary)
            }
            Toggle("Use custom folders for this collection", isOn:$custom)
            HStack {
                Spacer()
                Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Collect BIOS…") { confirm = true }
                    .disabled(custom && (source.isEmpty || game.isEmpty || (updateMaster && master.isEmpty)))
            }
        }.padding(24).frame(width:590).tint(arcadeOrange)
        .onAppear {
            source = model.folder
            master = shared
        }
        .alert(custom ? "Rebuild the game BIOS collection?" : "Update the shared BIOS collection?", isPresented:$confirm) {
            Button("Cancel", role:.cancel) {}
            Button("Collect BIOS", role:custom ? .destructive : nil) {
                if custom {
                    model.run("bios", source:source, target:game, master:updateMaster ? master : "")
                } else {
                    model.run("biosShared")
                }
                dismiss()
            }
        } message: {
            Text(custom
                 ? "Existing BIOS ZIPs in \(game) may be replaced or removed, even if no files match. Back up any files you need first." + (updateMaster ? "\n\nNew files will also be added to \(master)." : "")
                 : "Scan \(model.folder) and add new BIOS files to \(shared). Shared ZIPs will be rebuilt when new files are added.")
        }
    }
}

struct UpdateBar: View {
    @ObservedObject var updater: Updater
    let busy: Bool

    var body: some View {
        HStack(spacing:10) {
            switch updater.stage {
            case .available(let release):
                Label("Version \(release.version) is available. You have \(updater.version).", systemImage:"arrow.down.circle")
                Spacer()
                Button("What’s new") { updater.openRelease() }
                Button("Update") { Task { await updater.download() } }
                Button("Later") { updater.hidden = true }
            case .downloading(let release, let percent):
                Text("Downloading version \(release.version)").monospacedDigit()
                ProgressView(value:Double(percent), total:100).progressViewStyle(.linear)
            case .ready(let release, _):
                Label("Version \(release.version) is downloaded and its signature is valid.", systemImage:"checkmark.seal")
                Spacer()
                Button("Restart and update") { Task { await updater.installAndReopen() } }.disabled(busy)
                Button("Later") { updater.hidden = true }
            case .installing(let release):
                ProgressView().controlSize(.small)
                Text("Installing version \(release.version)")
                Spacer()
            case .idle, .checking:
                EmptyView()
            }
        }.fontWeight(.medium).padding(.horizontal,20).padding(.vertical,8).background(arcadeOrange.opacity(0.16))
    }
}

struct Screen: View {
    @ObservedObject var updater: Updater
    @StateObject var m = Model()
    @State var query = ""
    @State var filter = 1
    @State var showBIOS = false
    @State var confirmAll = false
    @AppStorage("checkUpdates") var checkUpdates = true
    var installing: Bool { if case .installing = updater.stage { true } else { false } }
    @AppStorage("includeBatchBIOS") var includeBIOS = true
    @State var confirmGame = false
    var currentGame: Game? { m.games.first { $0.id == m.selected } }
    var canExtract: Bool { m.ready && m.results[m.selected ?? ""]?.found == true }
    var visible: [Game] {
        m.games.filter { g in
            (filter == 0 || (filter == 1 ? m.results[g.id]?.available == true : m.results[g.id]?.found == true)) &&
            (query.isEmpty || [g.title,g.rom,g.file,g.id].joined(separator:" ").localizedCaseInsensitiveContains(query))
        }
    }
    private static let logo = Bundle.main.url(forResource: "HeaderLogo", withExtension: "png")
        .flatMap { NSImage(contentsOf: $0) } ?? NSApplication.shared.applicationIconImage!

    func folderChoice(save: Bool) -> some View {
        let path = save ? m.output : m.folder
        let missing = save ? m.missingSave : m.missingGames
        let title = save ? "Save folder" : "Games folder"
        return HStack(spacing:16) {
            Image(systemName: path.isEmpty ? (save ? "folder.badge.plus" : "folder") : "checkmark.circle.fill")
                .font(.title).foregroundStyle(arcadeOrange).frame(width:32)
            VStack(alignment:.leading, spacing:6) {
                Text(title).font(.headline)
                if let missing {
                    Text("Unavailable · " + missing).lineLimit(2).truncationMode(.middle)
                        .foregroundStyle(arcadeOrange).help(missing)
                } else if path.isEmpty {
                    Text(save ? "Where to save extracted ROMs, copied ZIPs and BIOS files." :
                            "An installed Neo Geo game or a folder containing several games.")
                        .foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
                } else {
                    Text(path).lineLimit(2).truncationMode(.middle).textSelection(.enabled).help(path)
                }
            }
            Spacer()
            Button(path.isEmpty ? "Choose…" : "Change…") { m.choose(outputMode:save) }
                .controlSize(.large).accessibilityLabel("Choose \(title.lowercased())")
        }.padding(20).frame(minHeight:100).background(.white.opacity(0.055),in:RoundedRectangle(cornerRadius:14))
    }

    var setup: some View {
        VStack(spacing:16) {
            Image(nsImage:Self.logo).renderingMode(.original).resizable().scaledToFit()
                .frame(width:102,height:102).accessibilityHidden(true)
            Text("Neo Geo ROM Extractor").font(.system(size:30,weight:.bold,design:.rounded))
            Text("Choose both folders to scan. Your games folder stays read-only.").font(.title3).foregroundStyle(.secondary)
                .padding(.bottom,12)
            if m.missingGames != nil || m.missingSave != nil {
                Label("Reconnect the drive and choose the missing folder again, or pick another location.",
                      systemImage:"exclamationmark.triangle.fill")
                    .foregroundStyle(arcadeOrange)
            }
            folderChoice(save:false)
            folderChoice(save:true)
            Label("The app remembers your choices. Extraction always needs confirmation.",systemImage:"info.circle")
                .foregroundStyle(.secondary).padding(.top,6)
        }.frame(maxWidth:620).padding(30).frame(maxWidth:.infinity,maxHeight:.infinity)
    }

    var header: some View {
        HStack(spacing: 14) {
            Image(nsImage: Self.logo).renderingMode(.original)
                .resizable().scaledToFit().frame(width: 72, height: 72)
                .accessibilityLabel("NG Extract")
            VStack(alignment:.leading) {
                Text("NEO GEO").font(.system(size: 20, weight: .black, design:.rounded)).tracking(2)
                Text("ROM Extractor").foregroundStyle(.secondary)
            }
            Spacer()
            Grid(alignment:.leading, horizontalSpacing:10, verticalSpacing:8) {
                GridRow {
                    Label("Games folder", systemImage:"lock").foregroundStyle(.secondary)
                        .help("Read-only. The extractor never saves files here.")
                    Text(m.folder).lineLimit(1).truncationMode(.middle).help(m.folder)
                    Button("Change…") { m.choose() }.accessibilityLabel("Change games folder")
                }
                GridRow {
                    Text("Save folder").foregroundStyle(.secondary)
                    Text(m.output).lineLimit(1).truncationMode(.middle).help(m.output)
                    Button("Change…") { m.choose(outputMode: true) }.accessibilityLabel("Change save folder")
                }
            }
            VStack(spacing:8) {
                Button { m.run(m.games.isEmpty ? "library" : "scan") } label: {
                    Label("Scan", systemImage:"viewfinder")
                }.help("Dry run · detect games without extracting")
                Button("Collect BIOS…") { showBIOS = true }
                    .help("Collect loose BIOS files using your games and save folders.")
                    .disabled(!m.ready)
            }
        }.padding(20).disabled(m.busy)
    }
    @ViewBuilder func gameStatus(_ game: Game) -> some View {
        let result = m.results[game.id]
        if m.activeGame == game.id {
            HStack(spacing:5) {
                ProgressView().controlSize(.mini)
                Text("Working").foregroundStyle(arcadeOrange)
            }
        } else if m.copiedWithoutExtraction(game) {
            Label("Copied",systemImage:"checkmark.circle.fill").foregroundStyle(.green)
                .help("Copied a matching ZIP. The archive contents were not verified.")
        } else if let outcome = m.outcomes[game.id] {
            switch outcome.status {
            case "SUCCESS": Label("Done",systemImage:"checkmark.circle.fill").foregroundStyle(.green)
            case "CANCELLED": Label("Cancelled",systemImage:"stop.circle").foregroundStyle(arcadeOrange)
            case "FAILED": Label("Failed",systemImage:"xmark.circle.fill").foregroundStyle(.red)
            default: Label("Skipped",systemImage:"minus.circle").foregroundStyle(.secondary)
                    .help("No raw game files found. ZIP copying is tracked separately.")
            }
        } else if m.batchRunning && result?.found == true {
            Label("Queued",systemImage:"clock").foregroundStyle(.secondary)
        } else if let result {
            if result.existing != nil {
                Image(systemName:"externaldrive.fill").help("Already saved")
            }
            Image(systemName:result.found ? "folder.fill" : (result.archive != nil ? "doc.zipper" : "minus.circle"))
                .foregroundStyle(result.available ? arcadeOrange : Color.secondary)
                .help(result.found ? "Game files found" : (result.archive != nil ? "Existing ZIP" : "No matching files"))
        }
    }

    var library: some View {
        VStack(spacing: 12) {
            TextField("Search games or MAME sets", text:$query).textFieldStyle(.roundedBorder)
            Picker("Show",selection:$filter) {
                Text("Your games (\(m.results.values.filter{$0.available}.count))").tag(1)
                Text("Ready to extract (\(m.extractable))").tag(2)
                Text("All supported games (\(m.games.count))").tag(0)
            }.pickerStyle(.menu)
                .help("Filter this list only. Extract all always checks your whole games folder.")
            if !m.copiedFolders.isEmpty {
                Menu {
                    ForEach(m.copiedFolders.indices, id:\.self) { index in
                        let item = m.copiedFolders[index]
                        Button("\(item.title) (\(item.count))") {
                            NSWorkspace.shared.open(URL(fileURLWithPath:item.folder))
                        }
                    }
                } label: {
                    Label("\(m.copiedCount) \(m.copiedCount == 1 ? "ZIP" : "ZIPs") copied", systemImage:"checkmark.circle.fill")
                }.help("Open a copied game folder in Finder")
            }
            ScrollViewReader { reader in
                List(visible, selection:$m.selected) { g in
                    VStack(alignment:.leading, spacing:4) {
                        Text(g.title).fontWeight(.medium).lineLimit(2)
                        HStack(spacing:6) {
                            Text(g.rom).font(.caption.monospaced()).foregroundStyle(.secondary)
                            if m.results[g.id]?.archive != nil {
                                Text("Existing ZIP").font(.caption.bold()).foregroundStyle(arcadeOrange)
                            }
                            Spacer(minLength:2)
                            gameStatus(g).font(.caption.bold()).fixedSize()
                        }.lineLimit(1)
                    }.padding(.vertical,5).tag(g.id).id(g.id)
                }.scrollContentBackground(.hidden).listStyle(.plain)
                .onChange(of:m.activeGame) { _, id in
                    if let id, m.results[id]?.found == true, visible.contains(where: { $0.id == id }) {
                        reader.scrollTo(id)
                    }
                }
            }
        }.padding(14).frame(width:295).background(.white.opacity(0.035))
        .onChange(of: visible.map(\.id)) { _, ids in
            if !ids.contains(m.selected ?? "") { m.selected = ids.first }
        }
    }

    func field(_ name: String, _ value: String) -> some View {
        HStack(alignment:.top) {
            Text(name).foregroundStyle(.secondary).frame(width:105, alignment:.leading)
            Text(value).textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
            Spacer()
        }
    }
    func details(_ game: Game) -> some View {
        let d = m.results[game.id]
        return VStack(alignment:.leading, spacing:14) {
            Text(d == nil ? "UNSCANNED" : d?.found == true ? "GAME FILES FOUND" : (d?.archive != nil ? "EXISTING ROM ZIP" : "NOT FOUND"))
                .font(.caption.bold()).tracking(1.4).foregroundStyle(d?.available == true ? arcadeOrange : .secondary)
            Text(game.title).font(.title.bold()).fixedSize(horizontal:false,vertical:true)
            if m.activeGame == game.id {
                Label("Processing this game", systemImage:"gearshape.2").foregroundStyle(arcadeOrange)
            } else if let outcome = m.outcomes[game.id] {
                HStack {
                    Text(outcome.status == "NOT FOUND" ? "Extraction skipped · No raw files" : "Extraction · " + outcome.status)
                        .font(.callout.bold())
                    if let path = outcome.log_path {
                        Button("Open game log") { NSWorkspace.shared.open(URL(fileURLWithPath:path)) }
                    }
                }
                if let reason = outcome.reason { Text(reason).foregroundStyle(.secondary) }
            }
            field("MAME set",game.rom)
            field("Game ID",game.id)
            field("Module",game.file)
            field("Required files",game.required.joined(separator:", "))
            if let d {
                if let path = d.existing { field("Already saved", path) }
                if let path = d.archive {
                    field("Existing ZIP", path)
                    let row = m.archives.first { $0.path == path }
                    Text(m.copiedNames.contains(game.rom.lowercased()) ? "A matching ZIP was copied. The original stays in place." :
                        (row?.reason ?? "Copy ZIPs and Extract all both include this archive. The original stays in place."))
                        .foregroundStyle(.secondary)
                    Text("Matched by filename only. Contents haven’t been verified.").font(.caption)
                }
                if d.found {
                    field("Matched by",d.method ?? "")
                    field("Game folder",d.game_folder ?? "")
                    field("Game files",d.source_folder ?? "")
                } else if d.archive != nil {
                    Text("No raw game files found. This ZIP already exists and needs no extraction.").foregroundStyle(.secondary)
                } else { Text("No matching game files. Check the folder names below and the required files, then scan again.").foregroundStyle(.secondary) }
            } else { Text("Scan to check availability without extracting.").foregroundStyle(.secondary) }
            DisclosureGroup("Recognised folder names") {
                Text(game.folders.joined(separator:" • ")).textSelection(.enabled).padding(.top,6)
            }
            DisclosureGroup("Extraction details") {
                VStack(alignment:.leading, spacing:10) {
                    field("Look in", game.subfolders.map { $0 == "." ? "game folder" : $0 }.joined(separator:", "))
                    field("Creates", game.outputs.joined(separator:", "))
                    Text(game.notes).font(.callout).textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
                }.padding(.top,8)
            }
        }.padding(22)
    }
    var batchZipCount: Int {
        m.archives.filter { $0.destination != nil && (includeBIOS || $0.kind != "BIOS") }.count
    }

    var scanSummary: String {
        let count = m.extractable == 0 ? m.archives.filter { $0.destination != nil }.count : batchZipCount
        return count == 0 ? m.summary : m.summary + " · \(count) ZIP\(count == 1 ? "" : "s") to copy"
    }

    var batchReview: some View {
        let zipCount = batchZipCount
        return VStack(alignment:.leading, spacing:16) {
            Text("Extract all games?").font(.title2.bold())
            Text("\(m.extractable) \(m.extractable == 1 ? "game" : "games") to extract  ·  \(zipCount) existing \(zipCount == 1 ? "ZIP" : "ZIPs") to copy").font(.headline)
            Text("Save folder: \(m.output)").textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
            VStack(alignment:.leading, spacing:8) {
                Label(includeBIOS ? "BIOS included" : "BIOS excluded",
                      systemImage:includeBIOS ? "checkmark.circle.fill" : "minus.circle")
                    .font(.headline).foregroundStyle(arcadeOrange)
                Text(includeBIOS
                     ? "Collect loose BIOS files and bundled BIOS ZIPs. Update the shared collection in extracted_bios."
                     : "Skip loose BIOS files and BIOS ZIPs. Game ZIPs will still be copied and built.")
                    .foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
            }.padding(14).frame(maxWidth:.infinity,alignment:.leading)
                .background(.white.opacity(0.06),in:RoundedRectangle(cornerRadius:10))
            Text("The app copies ZIPs first from every top-level folder containing neogeo.zip. This can include unrelated ZIPs. List filters don’t apply.")
                .fixedSize(horizontal:false,vertical:true)
            Label("Previous game results move to project_files/backups. A failed game may have no new output.", systemImage:"exclamationmark.triangle")
                .foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
            HStack {
                Spacer()
                Button("Cancel") { confirmAll = false }.keyboardShortcut(.cancelAction)
                Button("Extract all", role:.destructive) {
                    confirmAll = false
                    m.run("all", includeBIOS:includeBIOS)
                }
            }.controlSize(.large)
        }.padding(24).frame(width:520).tint(arcadeOrange)
    }

    var archiveReview: some View {
        VStack(alignment:.leading, spacing:14) {
            Text("Copy existing ZIPs").font(.title2.bold())
            Text("Copy ZIPs that came with your games without rebuilding ROMs. Extract all already copies ZIPs from top-level folders.")
            Picker("Look in", selection:$m.detectedOnly) {
                Text("Top-level folders").tag(false)
                Text("Detected games only").tag(true)
            }.pickerStyle(.segmented)
            Text(m.detectedOnly
                ? "Only detected raw game folders containing neogeo.zip qualify. All ZIPs inside are copied under the game title, even if the folder is nested. Search filters don’t apply."
                : "Each folder directly inside your games folder qualifies if it contains neogeo.zip anywhere inside. All its ZIPs will be copied, including BIOS and unrelated files. Search filters don’t apply.")
            Text("Originals stay in place. The app backs up matching output folders and processes the BIOS. Game ZIPs are copied as-is without checking their contents.").foregroundStyle(.secondary)
            Text("Games folder  \(m.folder)").textSelection(.enabled)
            if m.reviewRows.isEmpty {
                Text(m.detectedOnly ? "No matching ZIPs in detected game folders." : "No eligible folders or recognised ROM ZIPs found.").foregroundStyle(.secondary)
                Spacer()
            } else {
                List(m.reviewRows) { item in
                    VStack(alignment:.leading, spacing:5) {
                        Text((item.destination == nil ? "Skipped" : "Copy") + " · " + item.kind)
                            .font(.caption.bold()).foregroundStyle(item.destination == nil ? Color.secondary : arcadeOrange)
                        Text(item.path).textSelection(.enabled)
                        Text(item.destination.map { "→ " + $0 } ?? item.reason ?? "")
                            .font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
                    }.padding(.vertical,5)
                }
            }
            HStack {
                Text("\(m.copyCount) to copy · \(m.reviewRows.count - m.copyCount) skipped")
                Spacer()
                Button("Cancel") { m.reviewing = false }.keyboardShortcut(.cancelAction)
                Button("Copy all eligible ZIPs") {
                    m.reviewing = false
                    m.run(m.detectedOnly ? "collectDetected" : "collect")
                }.disabled(m.copyCount == 0 || m.busy)
            }
        }.padding(24).frame(width:640,height:560).tint(arcadeOrange)
    }

    var actions: some View {
        HStack {
            if let id = m.selected, let result = m.results[id], !result.found, let path = result.archive {
                Button("Show ZIP") { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:path)]) }
            } else {
                Button { confirmGame = true } label: {
                    Text("Extract game…").fontWeight(.semibold).foregroundStyle(ink)
                        .padding(.horizontal,16).padding(.vertical,8).background(arcadeOrange, in: Capsule())
                }.buttonStyle(.plain)
                    .opacity(canExtract ? 1 : 0.4).disabled(!canExtract)
                    .help(canExtract ? "Review this game before extracting" : "Select a game with detected raw files")
            }
            HStack(spacing:10) {
                Button("Extract all…") { confirmAll = true }.fixedSize().disabled(m.extractable == 0)
                Toggle("Include BIOS", isOn:$includeBIOS)
                    .toggleStyle(.checkbox).controlSize(.regular).fixedSize()
                    .help("Include loose BIOS files and BIOS ZIPs when using Extract all.")
            }.fixedSize().padding(6).padding(.trailing,4)
                .background(.white.opacity(0.05),in:RoundedRectangle(cornerRadius:12))
            Button { m.run("preview") } label: {
                VStack(spacing:1) {
                    Text("Copy ZIPs…").font(.body)
                    Text("(already in game folders)").font(.caption).foregroundStyle(.secondary)
                }.padding(.horizontal,10).padding(.vertical,5).contentShape(Rectangle())
            }.buttonStyle(.plain).background(.white.opacity(0.09),in:RoundedRectangle(cornerRadius:10))
                .help("Copy ZIPs included with your games without extracting raw files. Extract all already includes this step.")
            Spacer()
            Menu("Folders") {
                Button("Show all paths") { m.run("paths") }
                Divider()
                ForEach(["extracted_neogeo_games","extracted_bios","project_files/logs","project_files/backups","project_files/failed","project_files/game_modules"],id:\.self) { path in
                    Button(path) {
                        let base = path == "project_files/game_modules" ? home : m.destination
                        let url = base.appendingPathComponent(path)
                        NSWorkspace.shared.open(FileManager.default.fileExists(atPath:url.path) ? url : base)
                    }
                }
                Button("Extractor folder") { NSWorkspace.shared.open(appFolder) }
            }.fixedSize()
        }.controlSize(.regular).padding(.horizontal,12).padding(.vertical,8).disabled(!m.ready)
    }
    var activity: some View {
        VStack(alignment:.leading) {
            HStack {
                if m.busy { ProgressView().controlSize(.small) }
                Text(m.cancelling ? "Cancelling safely…" : m.status)
                    .fontWeight(.semibold).foregroundStyle(arcadeOrange).lineLimit(2).help(m.status)
                if m.canCancel {
                    Button("Cancel", role:.destructive) { m.cancel() }
                        .disabled(m.cancelling)
                        .help("Stop processing. Any save already in progress will finish first.")
                }
                Spacer()
                if let path = m.report {
                    Button("Open log") { NSWorkspace.shared.open(URL(fileURLWithPath:path)) }
                }
                if let path = m.reveal {
                    Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:path)]) }
                }
                Button("Copy activity") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(m.log,forType:.string)
                }.disabled(m.log.isEmpty)
            }
            ScrollViewReader { reader in
                ScrollView {
                    Text(m.log.isEmpty ? "Activity will appear here." : m.log)
                        .font(.system(size:12,design:.monospaced)).textSelection(.enabled)
                        .frame(maxWidth:.infinity,alignment:.leading)
                    Color.clear.frame(height:1).id("end")
                }.onChange(of:m.log.count) { _, _ in reader.scrollTo("end") }
            }
        }.padding(16).frame(height:190).background(.black.opacity(0.28))
    }
    var workspace: some View {
        VStack(spacing:0) {
            header
            if m.batchRunning {
                HStack(spacing:16) {
                    Text(m.progressLabel).fontWeight(.medium).monospacedDigit()
                    ProgressView(value:Double(m.outcomes.count),total:Double(max(m.games.count,1)))
                        .progressViewStyle(.linear)
                }.padding(.horizontal,20).padding(.vertical,12).background(arcadeOrange.opacity(0.10))
            } else if !m.summary.isEmpty {
                HStack {
                    Label(scanSummary, systemImage:"viewfinder").fontWeight(.medium)
                    Spacer()
                    Button("Open save folder") { NSWorkspace.shared.open(m.destination) }
                }.padding(.horizontal,20).padding(.vertical,8).background(arcadeOrange.opacity(0.10))
            }
            Divider()
            HStack(spacing:0) {
                library
                VStack(spacing:0) {
                    ScrollView {
                        if let game = visible.first(where:{$0.id == m.selected}) { details(game) }
                        else if m.busy {
                            ProgressView(m.status).padding(40)
                        } else if m.ready && !m.results.values.contains(where: \.available) {
                            ContentUnavailableView("No supported games found", systemImage:"folder.badge.questionmark",
                                description:Text("Choose a game installation or its parent folder. Select All supported games to check required files, or use Copy ZIPs to review existing archives."))
                                .padding(.top,24)
                        } else {
                            Text(m.ready ? "No matching games. Change the list filter or clear your search." : "Check both folders and scan again.").padding(30)
                        }
                    }.frame(maxWidth:.infinity,maxHeight:.infinity)
                    actions
                    activity
                }
            }
        }
    }
    var body: some View {
        VStack(spacing:0) {
            if !updater.hidden && updater.stage != .idle && updater.stage != .checking {
                UpdateBar(updater:updater, busy:m.busy)
            }
            Group {
                if m.configured { workspace } else { setup }
            }.disabled(installing)
        }
        .frame(minWidth:900,minHeight:700).background(ink).tint(arcadeOrange).preferredColorScheme(.dark)
        .interactiveDismissDisabled(m.busy)
        .onAppear { m.restoreLocations() }
        .task { if checkUpdates { await updater.check(asked:false) } }
        .background {
            // A view can present only one alert, so update messages get their own.
            Color.clear.alert(item:$updater.notice) { notice in
                Alert(title:Text(notice.title),message:Text(notice.message),dismissButton:.default(Text("OK")))
            }
        }
        .onChange(of: m.status) { _, value in
            if value == "Scanning" { query = ""; filter = 1 }
        }
        .sheet(isPresented:$showBIOS) { BIOSPanel(model:m) }
        .sheet(isPresented:$m.reviewing) { archiveReview }
        .alert(item:$m.notice) { notice in
            Alert(title:Text(notice.title),message:Text(notice.message),dismissButton:.default(Text("OK")))
        }
        .alert("Extract this game?",isPresented:$confirmGame,presenting:currentGame) { game in
            Button("Cancel",role:.cancel) {}
            Button("Extract game") { m.run("one",gameID:game.id) }
        } message: { game in
            Text("\(game.title)\n\nSave \(game.outputs.joined(separator:", ")) under \(m.output)/extracted_neogeo_games. BIOS files are collected automatically.\n\nIf this game already has a results folder, it will move to project_files/backups before extraction.")
        }
        .sheet(isPresented:$confirmAll) { batchReview }
    }
}

@main struct Extractor: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var updater = Updater()
    @AppStorage("checkUpdates") private var checkUpdates = true
    var body: some Scene {
        Window("Neo Geo Extractor",id:"main") { Screen(updater:updater) }.defaultSize(width:980,height:760)
            .commands {
                CommandGroup(after:.appInfo) {
                    Button("Check for Updates…") { Task { await updater.check(asked:true) } }
                    Toggle("Check for Updates When Opened", isOn:$checkUpdates)
                }
            }
    }
}
