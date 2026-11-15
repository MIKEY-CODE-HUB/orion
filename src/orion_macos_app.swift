import Cocoa
import WebKit

// =============================================================================
// ORION M4: Native macOS Operator Console & Strategic Workbench Shell
// Native Cocoa / AppKit desktop application hosting two synchronized windows:
// 1. Operator Console Window (Two-way interaction, circular HUD, receipts)
// 2. Strategic Workbench Window (Projects, durable DAG tasks, agents, policy)
// Includes Menu Bar Status Item (Tray) & Global Keyboard Shortcuts
// =============================================================================

class OrionAppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    var consoleWindow: NSWindow!
    var workbenchWindow: NSWindow!
    var consoleWebView: WKWebView!
    var workbenchWebView: WKWebView!
    var statusItem: NSStatusItem!
    
    var token: String = ""
    var isSnapshotMode: Bool = false
    var snapshotOutputDir: String = "docs/screenshots"
    
    var consoleLoaded = false
    var workbenchLoaded = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        loadDashboardToken()
        setupMenuBar()
        setupWindows()
        
        if isSnapshotMode {
            print("[ORION M4] Snapshot mode active. Rendering windows for PNG capture...")
            consoleWindow.orderFront(nil)
            workbenchWindow.orderFront(nil)
        } else {
            print("[ORION M4] Native macOS Desktop Shell initialized.")
            print("[ORION M4] Console: ⌘1 | Workbench: ⌘2 | Emergency Stop: ⌘E")
            consoleWindow.makeKeyAndOrderFront(nil)
            workbenchWindow.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
        }
    }

    func loadDashboardToken() {
        let homeDir = FileManager.default.homeDirectoryForCurrentUser
        let tokenPath = homeDir.appendingPathComponent(".openjarvis/.state/dashboard_token")
        if let rawToken = try? String(contentsOf: tokenPath, encoding: .utf8) {
            token = rawToken.trimmingCharacters(in: .whitespacesAndNewlines)
        }
    }

    func setupMenuBar() {
        // Status Bar Menu Item (System Tray)
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let button = statusItem.button {
            button.title = "✦ ORION"
            button.toolTip = "ORION Autonomous Personal AI"
        }

        let menu = NSMenu(title: "ORION Menu")
        menu.addItem(NSMenuItem(title: "Show Operator Console", action: #selector(showConsole), keyEquivalent: "1"))
        menu.addItem(NSMenuItem(title: "Show Strategic Workbench", action: #selector(showWorkbench), keyEquivalent: "2"))
        menu.addItem(NSMenuItem.separator())
        menu.addItem(NSMenuItem(title: "Inspect Approved Project", action: #selector(triggerApprovedInspection), keyEquivalent: "i"))
        
        let stopItem = NSMenuItem(title: "Emergency Stop", action: #selector(triggerEmergencyStop), keyEquivalent: "e")
        menu.addItem(stopItem)
        menu.addItem(NSMenuItem.separator())
        menu.addItem(NSMenuItem(title: "Capture Screenshots", action: #selector(captureSnapshotsManually), keyEquivalent: "s"))
        menu.addItem(NSMenuItem.separator())
        menu.addItem(NSMenuItem(title: "Quit Orion", action: #selector(quitApp), keyEquivalent: "q"))

        statusItem.menu = menu

        // Main Application Menu
        let mainMenu = NSMenu()
        let appMenuItem = NSMenuItem()
        mainMenu.addItem(appMenuItem)
        let appMenu = NSMenu()
        appMenu.addItem(NSMenuItem(title: "About Orion", action: nil, keyEquivalent: ""))
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(NSMenuItem(title: "Quit Orion", action: #selector(quitApp), keyEquivalent: "q"))
        appMenuItem.submenu = appMenu
        NSApp.mainMenu = mainMenu
    }

    func setupWindows() {
        let config = WKWebViewConfiguration()
        let pref = WKWebpagePreferences()
        pref.allowsContentJavaScript = true
        config.defaultWebpagePreferences = pref

        // 1. Console Window (880 x 740)
        let consoleRect = NSRect(x: 60, y: 120, width: 880, height: 740)
        consoleWindow = NSWindow(
            contentRect: consoleRect,
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        consoleWindow.title = "ORION // Operator Console"
        consoleWindow.backgroundColor = NSColor(red: 8/255.0, green: 17/255.0, blue: 31/255.0, alpha: 1.0)
        consoleWindow.isReleasedWhenClosed = false

        consoleWebView = WKWebView(frame: consoleWindow.contentView!.bounds, configuration: config)
        consoleWebView.autoresizingMask = [.width, .height]
        consoleWebView.navigationDelegate = self
        consoleWindow.contentView?.addSubview(consoleWebView)

        // 2. Workbench Window (1120 x 820)
        let workbenchRect = NSRect(x: 960, y: 80, width: 1120, height: 820)
        workbenchWindow = NSWindow(
            contentRect: workbenchRect,
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        workbenchWindow.title = "ORION // Strategic Workbench"
        workbenchWindow.backgroundColor = NSColor(red: 8/255.0, green: 17/255.0, blue: 31/255.0, alpha: 1.0)
        workbenchWindow.isReleasedWhenClosed = false

        workbenchWebView = WKWebView(frame: workbenchWindow.contentView!.bounds, configuration: config)
        workbenchWebView.autoresizingMask = [.width, .height]
        workbenchWebView.navigationDelegate = self
        workbenchWindow.contentView?.addSubview(workbenchWebView)

        // Authenticate via localhost session exchange and load URLs (No query param tokens)
        let port = ProcessInfo.processInfo.environment["ORION_PORT"] ?? "8420"
        authenticateAndLoadWebViews(port: port)
    }

    func authenticateAndLoadWebViews(port: String, attemptsLeft: Int = 12) {
        guard let authUrl = URL(string: "http://127.0.0.1:\(port)/api/auth/session") else { return }
        var request = URLRequest(url: authUrl)
        request.httpMethod = "POST"
        request.setValue(token, forHTTPHeaderField: "X-Orion-Token")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        let task = URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            guard let self = self else { return }
            var sessionCookie: HTTPCookie? = nil
            if let httpResp = response as? HTTPURLResponse,
               let fields = httpResp.allHeaderFields as? [String: String],
               let url = response?.url {
                let cookies = HTTPCookie.cookies(withResponseHeaderFields: fields, for: url)
                sessionCookie = cookies.first(where: { $0.name == "orion_session" })
            }

            if sessionCookie == nil && attemptsLeft > 1 {
                // Backend may still be initializing or starting up; retry smoothly
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                    self.authenticateAndLoadWebViews(port: port, attemptsLeft: attemptsLeft - 1)
                }
                return
            }

            DispatchQueue.main.async {
                let cookieStore = WKWebsiteDataStore.default().httpCookieStore
                let loadViews = {
                    let consoleUrl = URL(string: "http://127.0.0.1:\(port)/console")!
                    let workbenchUrl = URL(string: "http://127.0.0.1:\(port)/workbench")!
                    self.consoleWebView.load(URLRequest(url: consoleUrl))
                    self.workbenchWebView.load(URLRequest(url: workbenchUrl))
                }

                if let cookie = sessionCookie {
                    cookieStore.setCookie(cookie) {
                        loadViews()
                    }
                } else {
                    loadViews()
                }
            }
        }
        task.resume()
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if webView == consoleWebView {
            consoleLoaded = true
        } else if webView == workbenchWebView {
            workbenchLoaded = true
        }

        if isSnapshotMode && consoleLoaded && workbenchLoaded {
            // Give Javascript 1.5 seconds to populate DOM and fetch state
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.8) {
                self.performSnapshotCapture()
            }
        }
    }

    @objc func showConsole() {
        consoleWindow.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc func showWorkbench() {
        workbenchWindow.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc func triggerApprovedInspection() {
        showWorkbench()
        workbenchWebView.evaluateJavaScript("runApprovedFolderInspection();", completionHandler: nil)
    }

    @objc func triggerEmergencyStop() {
        consoleWebView.evaluateJavaScript("triggerEmergencyStop();", completionHandler: nil)
    }

    @objc func captureSnapshotsManually() {
        performSnapshotCapture()
    }

    func performSnapshotCapture() {
        let fileManager = FileManager.default
        let outDir = URL(fileURLWithPath: snapshotOutputDir)
        try? fileManager.createDirectory(at: outDir, withIntermediateDirectories: true, attributes: nil)

        let consoleSnapPath = outDir.appendingPathComponent("orion_m4_console.png")
        let workbenchSnapPath = outDir.appendingPathComponent("orion_m4_workbench.png")

        print("[ORION M4] Capturing Console Window snapshot...")
        let snapConfig = WKSnapshotConfiguration()

        consoleWebView.takeSnapshot(with: snapConfig) { [weak self] image, error in
            guard let self = self, let img = image else {
                print("[ERROR] Console snapshot failed: \(String(describing: error))")
                return
            }
            if let tiffData = img.tiffRepresentation,
               let bitmap = NSBitmapImageRep(data: tiffData),
               let pngData = bitmap.representation(using: .png, properties: [:]) {
                try? pngData.write(to: consoleSnapPath)
                print("[SUCCESS] Saved Console screenshot: \(consoleSnapPath.path) (\(pngData.count) bytes)")
            }

            print("[ORION M4] Capturing Workbench Window snapshot...")
            self.workbenchWebView.takeSnapshot(with: snapConfig) { [weak self] wbImg, wbErr in
                guard let self = self, let wb = wbImg else {
                    print("[ERROR] Workbench snapshot failed: \(String(describing: wbErr))")
                    return
                }
                if let tiffData = wb.tiffRepresentation,
                   let bitmap = NSBitmapImageRep(data: tiffData),
                   let pngData = bitmap.representation(using: .png, properties: [:]) {
                    try? pngData.write(to: workbenchSnapPath)
                    print("[SUCCESS] Saved Workbench screenshot: \(workbenchSnapPath.path) (\(pngData.count) bytes)")
                }

                if self.isSnapshotMode {
                    print("[ORION M4] All snapshots captured successfully. Exiting.")
                    NSApp.terminate(nil)
                }
            }
        }
    }

    @objc func quitApp() {
        NSApp.terminate(nil)
    }
}

// =============================================================================
// Main Entrypoint
// =============================================================================
let app = NSApplication.shared
let delegate = OrionAppDelegate()

for (idx, arg) in CommandLine.arguments.enumerated() {
    if arg == "--snapshot-only" {
        delegate.isSnapshotMode = true
    } else if arg == "--output-dir" && idx + 1 < CommandLine.arguments.count {
        delegate.snapshotOutputDir = CommandLine.arguments[idx + 1]
    }
}

app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
