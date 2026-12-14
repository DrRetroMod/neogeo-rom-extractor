import SwiftUI
import AppKit
import UniformTypeIdentifiers

let home = Bundle.main.bundleURL.deletingLastPathComponent()
let arcadeOrange = Color(red: 1, green: 0.55, blue: 0.16)
let ink = Color(red: 0.065, green: 0.079, blue: 0.11)

struct Game: Decodable, Identifiable {
    let id, title, rom, file: String
    let required, folders, subfolders, outputs: [String]
    let direct: Bool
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
struct Event: Decodable {
    let outcomes: [Outcome]?
    let completed, report, reveal: String?
    let inventory: [Archive]?
    let detectedInventory: [Archive]?
    let game: Game?
    let detection: Detection?
    let summary: String?
}

@MainActor final class Model: ObservableObject {
    @Published var games = [Game]()
    @Published var results = [String: Detection]()
    @Published var selected: String?
    @Published var log = ""
    @Published var busy = false
    @Published var status = "Ready"
    @Published var folder = UserDefaults.standard.string(forKey: "source") ?? home.deletingLastPathComponent().path

    @Published var output = UserDefaults.standard.string(forKey: "output") ?? home.path
    @Published var summary = ""
    @Published var archives: [Archive] = []
    @Published var detectedArchives: [Archive] = []
    @Published var detectedOnly = false
    @Published var reviewing = false
    @Published var outcomes = [String: Outcome]()
    @Published var report: String?
    @Published var reveal: String?
    var reviewRows: [Archive] { detectedOnly ? detectedArchives : archives }
    var copyCount: Int { reviewRows.filter { $0.destination != nil }.count }
    var destination: URL { URL(fileURLWithPath: output) }

    func choose(outputMode: Bool = false) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = outputMode
        panel.directoryURL = outputMode ? destination : URL(fileURLWithPath: folder)
        panel.prompt = outputMode ? "Use folder" : "Choose and scan"
        panel.message = outputMode
            ? "Games and BIOS files go into extracted_neogeo_games and extracted_bios here."
            : "Choose a game folder or a collection to scan."
        if panel.runModal() == .OK, let url = panel.url {
            if outputMode { output = url.path } else { folder = url.path }
            UserDefaults.standard.set(url.path, forKey: outputMode ? "output" : "source")
            run("scan")
        }
    }

    func convert(_ game: Game) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.directoryURL = URL(fileURLWithPath: results[game.id]?.source_folder ?? folder)
        panel.message = "Build only \(game.outputs.joined()). Choose the folder containing \(game.required.joined(separator: ", ")). This skips BIOS and ZIP collection."
        guard panel.runModal() == .OK, let source = panel.url else { return }
        let save = NSSavePanel()
        save.directoryURL = destination
        save.nameFieldStringValue = game.outputs[0]
        save.allowedContentTypes = [.zip]
        guard save.runModal() == .OK, let zip = save.url else { return }
        run("convert", source: source.path, gameID: game.id, target: zip.path)
    }

    func run(_ action: String, source: String? = nil, gameID: String? = nil,
             target: String? = nil, master: String = "") {
        guard !busy else { return }
        busy = true
        log = ""
        report = nil
        reveal = nil
        let id = gameID ?? selected ?? ""
        if action == "scan" { results.removeAll(); summary = ""; archives = []; outcomes.removeAll() }
        if action == "preview" { detectedOnly = false }
        if ["all", "collect", "collectDetected"].contains(action) { outcomes.removeAll() }
        if action == "one" { outcomes[id] = nil }
        status = ["bios":"Collecting BIOS", "convert":"Converting game", "preview":"Checking ZIPs", "library":"Loading modules", "scan":"Scanning", "one":"Extracting game",
                  "all":"Extracting all", "collect":"Copying existing ZIPs",
                  "collectDetected":"Copying detected games’ ZIPs", "paths":"Loading paths"][action]!
        Task {
            defer {
                busy = false
                if action == "library", !games.isEmpty, UserDefaults.standard.string(forKey: "source") != nil {
                    run("scan")
                }
            }
            let process = Process()
            let pipe = Pipe()
            process.standardOutput = pipe
            process.standardError = pipe
            process.executableURL = URL(fileURLWithPath: "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3")
            process.arguments = ["-B","-u",home.appendingPathComponent("desktop.py").path,
                                 action,source ?? folder,id,target ?? output,master]
            process.currentDirectoryURL = home
            var completed: String?
            do {
                try process.run()
                try pipe.fileHandleForWriting.close()
                for try await line in pipe.fileHandleForReading.bytes.lines {
                    if line.hasPrefix("@desktop ") {
                        let event = try JSONDecoder().decode(Event.self, from: Data(line.dropFirst(9).utf8))
                        if let message = event.completed {
                            completed = message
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
                if process.terminationStatus != 0 { status = "Error · See activity" }
                else if action == "preview" {
                    status = "ZIP review complete"
                    reviewing = true
                }
                else if action == "library" { status = "\(games.count) modules loaded" }
                else if let completed { status = completed }
                else if action == "paths" { status = "Extractor paths" }
                else { status = log.split(separator: "\n").last.map(String.init) ?? "Done" }
                if action == "scan", process.terminationStatus == 0 {
                    status = "Scan complete"
                    if let match = games.first(where: { results[$0.id]?.available == true }) {
                        selected = match.id
                    }
                }
            } catch {
                status = "Error · See activity"
                log += error.localizedDescription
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
    @State private var updateMaster = false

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
                let url = URL(fileURLWithPath: path.wrappedValue.isEmpty ? model.folder : path.wrappedValue)
                panel.directoryURL = FileManager.default.fileExists(atPath:url.path) ? url : url.deletingLastPathComponent()
                if panel.runModal() == .OK, let selected = panel.url { path.wrappedValue = selected.path }
            }.accessibilityLabel("Choose \(title)")
        }
    }
    var body: some View {
        VStack(alignment:.leading, spacing:16) {
            Text("Collect loose BIOS files").font(.title2.bold())
            Text("Scan a folder and its subfolders for BIOS files. The collector checks known hashes and saves supported non-standard extras separately. For an existing neogeo.zip, use Copy ZIPs.")
            folder("Scan folder", $source, output:false)
            folder("Game BIOS", $game, output:true)
            Toggle("Also update the master BIOS collection", isOn:$updateMaster)
            if updateMaster { folder("Master BIOS", $master, output:true) }
            Text("Use a dedicated game BIOS folder. The collector can replace loose files and rebuild or remove existing BIOS ZIPs there. The master folder keeps conflicting files.").foregroundStyle(.secondary)
            HStack {
                Spacer()
                Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Collect BIOS") {
                    model.run("bios", source:source, target:game, master:updateMaster ? master : "")
                    dismiss()
                }.disabled(source.isEmpty || game.isEmpty || (updateMaster && master.isEmpty))
            }
        }.padding(24).frame(width:590).tint(arcadeOrange)
        .onAppear {
            game = model.destination.appendingPathComponent("bios").path
            master = model.destination.appendingPathComponent("extracted_bios").path
            if let id = model.selected, let path = model.results[id]?.source_folder { source = path }
        }
    }
}

struct Screen: View {
    @StateObject var m = Model()
    @State var query = ""
    @State var filter = 0
    @State var showBIOS = false
    @State var confirm = false
    var visible: [Game] {
        m.games.filter { g in
            (filter == 0 || (filter == 1 ? m.results[g.id]?.available == true : m.results[g.id]?.found == true)) &&
            (query.isEmpty || [g.title,g.rom,g.file,g.id].joined(separator:" ").localizedCaseInsensitiveContains(query))
        }
    }
    private static let logo = Bundle.main.url(forResource: "HeaderLogo", withExtension: "png")
        .flatMap { NSImage(contentsOf: $0) } ?? NSApplication.shared.applicationIconImage!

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
                    Text("Source").foregroundStyle(.secondary)
                    Text(m.folder).lineLimit(1).truncationMode(.middle).help(m.folder)
                    Button("Choose…") { m.choose() }.accessibilityLabel("Choose source folder")
                }
                GridRow {
                    Text("Output").foregroundStyle(.secondary)
                    Text(m.output).lineLimit(1).truncationMode(.middle).help(m.output)
                    Button("Choose…") { m.choose(outputMode: true) }.accessibilityLabel("Choose output folder")
                }
            }
            VStack(spacing:8) {
                Button { m.run("scan") } label: {
                    Label("Scan", systemImage:"viewfinder")
                }.help("Dry run · detect games without extracting")
                Menu("Tools") {
                    Button("Collect loose BIOS files…") { showBIOS = true }
                    Section("Build ZIP directly from raw files") {
                        ForEach(m.games.filter(\.direct)) { game in
                            Button(game.title + "…") { m.convert(game) }
                        }
                    }
                }.fixedSize()
            }
        }.padding(20).disabled(m.busy)
    }
    var library: some View {
        VStack(spacing: 12) {
            TextField("Search games or MAME sets", text:$query).textFieldStyle(.roundedBorder)
            Picker("",selection:$filter) {
                Text("All \(m.games.count)").tag(0)
                Text("Found \(m.results.values.filter{$0.available}.count)").tag(1)
                Text("Raw \(m.results.values.filter{$0.found}.count)").tag(2)
            }.labelsHidden().pickerStyle(.segmented)
                .help("Found includes existing ZIPs. Raw shows only detected extraction sources.")
            List(visible, selection:$m.selected) { g in
                HStack {
                    VStack(alignment:.leading, spacing:4) {
                        Text(g.title).fontWeight(.medium).lineLimit(2)
                        HStack {
                            Text(g.rom).font(.caption.monospaced()).foregroundStyle(.secondary)
                            if m.results[g.id]?.archive != nil {
                                Text("Existing ZIP").font(.caption.bold()).foregroundStyle(arcadeOrange)
                            }
                        }
                    }
                    Spacer()
                    if let d = m.results[g.id] {
                        if d.existing != nil { Image(systemName:"externaldrive.fill").help("Already in output") }
                        Image(systemName:d.found ? "checkmark.circle.fill" : (d.archive != nil ? "doc.zipper" : "minus.circle"))
                            .foregroundStyle(d.available ? arcadeOrange : Color.secondary)
                    }
                }.padding(.vertical,5).tag(g.id)
            }.scrollContentBackground(.hidden).listStyle(.plain)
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
            Text(d == nil ? "UNSCANNED" : d!.found ? "SOURCE FOUND" : (d?.archive != nil ? "EXISTING ROM ZIP" : "NOT FOUND"))
                .font(.caption.bold()).tracking(1.4).foregroundStyle(d?.available == true ? arcadeOrange : .secondary)
            Text(game.title).font(.title.bold()).fixedSize(horizontal:false,vertical:true)
            if let outcome = m.outcomes[game.id] {
                HStack {
                    Text("Extraction · " + outcome.status).font(.callout.bold())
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
                if let path = d.existing { field("Already in output", path) }
                if let path = d.archive {
                    field("Existing ZIP", path)
                    let row = m.archives.first { $0.path == path }
                    Text(row?.reason ?? "Included in Copy ZIPs. The original stays in place.")
                        .foregroundStyle(.secondary)
                    Text("Matched by filename only. Contents haven’t been verified.").font(.caption)
                }
                if d.found {
                    field("Matched by",d.method ?? "")
                    field("Game folder",d.game_folder ?? "")
                    field("Source",d.source_folder ?? "")
                } else if d.archive != nil {
                    Text("No raw game files found. This ZIP already exists and needs no extraction.").foregroundStyle(.secondary)
                } else { Text(d.reason ?? "Source unavailable").foregroundStyle(.secondary) }
            } else { Text("Scan to check availability without extracting.").foregroundStyle(.secondary) }
            DisclosureGroup("Recognised folder names") {
                Text(game.folders.joined(separator:" • ")).textSelection(.enabled).padding(.top,6)
            }
            DisclosureGroup("Extraction details") {
                VStack(alignment:.leading, spacing:10) {
                    field("Look in", game.subfolders.map { $0 == "." ? "game folder" : $0 }.joined(separator:", "))
                    field("Creates", game.outputs.joined(separator:", "))
                    Text(game.notes).font(.callout).textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
                    if game.direct { Button("Build ZIP directly from raw files…") { m.convert(game) }.disabled(m.busy) }
                }.padding(.top,8)
            }
        }.padding(22)
    }
    var archiveReview: some View {
        VStack(alignment:.leading, spacing:14) {
            Text("Copy existing ZIPs").font(.title2.bold())
            Picker("Look in", selection:$m.detectedOnly) {
                Text("Top-level folders").tag(false)
                Text("Detected games only").tag(true)
            }.pickerStyle(.segmented)
            Text(m.detectedOnly
                ? "Only detected raw game folders containing neogeo.zip qualify. All ZIPs inside are copied under the game title, even if the folder is nested. Search filters don’t apply."
                : "Each top-level source folder containing neogeo.zip anywhere inside qualifies. All ZIPs in that folder will be copied, including BIOS and unrelated files. Search filters don’t apply.")
            Text("Originals stay in place. The app backs up matching output folders and processes the BIOS. Game ZIPs are copied as-is without checking their contents.").foregroundStyle(.secondary)
            Text("Source  \(m.folder)").textSelection(.enabled)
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
        }.padding(24).frame(width:640,height:510).tint(arcadeOrange)
    }

    var actions: some View {
        HStack {
            if let id = m.selected, let result = m.results[id], !result.found, let path = result.archive {
                Button("Show ZIP") { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:path)]) }
            } else {
            Button("Extract game") { m.run("one") }.disabled(m.selected == nil)
                .buttonStyle(.plain).fontWeight(.semibold).foregroundStyle(ink).padding(.horizontal,16).padding(.vertical,8).background(arcadeOrange, in: Capsule())
            }
            Button("Extract all") { confirm = true }
            Button("Copy ZIPs…") { m.run("preview") }
                .help("Review existing ZIPs and their destinations before copying")
            Spacer()
            Menu("Folders") {
                Button("Show all paths") { m.run("paths") }
                Divider()
                ForEach(["extracted_neogeo_games","extracted_bios","project_files/logs","project_files/backups","project_files/failed","project_files/game_modules"],id:\.self) { path in
                    Button(path) {
                        let base = path.hasPrefix("extracted_") ? m.destination : home
                        let url = base.appendingPathComponent(path)
                        NSWorkspace.shared.open(FileManager.default.fileExists(atPath:url.path) ? url : base)
                    }
                }
                Button("Extractor folder") { NSWorkspace.shared.open(home) }
            }.fixedSize()
        }.controlSize(.large).padding(.horizontal,20).padding(.vertical,12).disabled(m.busy)
    }
    var activity: some View {
        VStack(alignment:.leading) {
            HStack {
                if m.busy { ProgressView().controlSize(.small) }
                Text(m.status).fontWeight(.semibold).foregroundStyle(arcadeOrange)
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
    var body: some View {
        VStack(spacing:0) {
            header
            if !m.summary.isEmpty {
                HStack {
                    Label(m.summary, systemImage:"viewfinder").fontWeight(.medium)
                    Spacer()
                    Button("Open output") { NSWorkspace.shared.open(m.destination) }
                }.padding(.horizontal,20).padding(.vertical,8).background(arcadeOrange.opacity(0.10))
            }
            Divider()
            HStack(spacing:0) {
                library
                VStack(spacing:0) {
                    ScrollView {
                        if let game = visible.first(where:{$0.id == m.selected}) { details(game) }
                        else { Text("No game selected").padding(30) }
                    }.frame(maxWidth:.infinity,maxHeight:.infinity)
                    actions
                    activity
                }
            }
        }.frame(minWidth:880,minHeight:690).background(ink).tint(arcadeOrange).preferredColorScheme(.dark)
        .onAppear { m.run("library") }
        .onChange(of: m.status) { _, value in
            if value == "Scanning" { query = ""; filter = 0 }
        }
        .sheet(isPresented:$showBIOS) { BIOSPanel(model:m) }
        .sheet(isPresented:$m.reviewing) { archiveReview }
        .alert("Extract all games?",isPresented:$confirm) {
            Button("Cancel",role:.cancel) {}
            Button("Continue") { m.run("all") }
        } message: {
            Text("Under \(m.folder), every game folder containing neogeo.zip will have all its ZIPs copied. This ignores search filters. " + "Batch extraction then processes every module and can replace or remove previous output, including on failure.")
        }
    }
}

@main struct Extractor: App {
    var body: some Scene {
        Window("Neo Geo Extractor",id:"main") { Screen() }.defaultSize(width:980,height:760)
    }
}
