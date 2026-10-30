import AppKit
import Foundation
import Darwin

// Ensure single instance via Darwin flock
let lockDir = "/Users/mikey/.openjarvis/.state/locks"
try? FileManager.default.createDirectory(atPath: lockDir, withIntermediateDirectories: true)
let lockPath = "\(lockDir)/wake_watcher.lock"
let fd = open(lockPath, O_CREAT | O_WRONLY, 0o644)
if fd >= 0 {
    if flock(fd, LOCK_EX | LOCK_NB) != 0 {
        print("Wake watcher already running. Exiting.")
        exit(0)
    }
}

class WakeObserver {
    init() {
        NSWorkspace.shared.notificationCenter.addObserver(
            self,
            selector: #selector(onWake),
            name: NSWorkspace.didWakeNotification,
            object: nil
        )
        print("Orion Wake Watcher active and locked.")
    }

    @objc func onWake(note: Notification) {
        print("Mac wake detected!")
        // 1. Show notification banner
        let script = "display notification \"Welcome back, Sir. Orion is online.\" with title \"Orion\""
        if let appleScript = NSAppleScript(source: script) {
            var error: NSDictionary?
            appleScript.executeAndReturnError(&error)
        }
        
        // 2. Play greeting audio
        let audioPath = "/Users/mikey/.openjarvis/voices/wake_greeting.mp3"
        if FileManager.default.fileExists(atPath: audioPath) {
            let process = Process()
            process.executableURL = URL(fileURLWithPath: "/usr/bin/afplay")
            process.arguments = [audioPath]
            try? process.run()
        }
    }
}

let observer = WakeObserver()
RunLoop.main.run()
