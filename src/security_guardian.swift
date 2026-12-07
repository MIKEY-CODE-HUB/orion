import AppKit
import Foundation
import Darwin

setbuf(stdout, nil)

let stateDir = "/Users/mikey/.openjarvis/.state"
let lockDir = "\(stateDir)/locks"
try? FileManager.default.createDirectory(atPath: lockDir, withIntermediateDirectories: true)
let lockPath = "\(lockDir)/security_guardian.lock"

// 1. Single Instance Kernel Lock
let fd = open(lockPath, O_CREAT | O_WRONLY, 0o644)
if fd >= 0 {
    if flock(fd, LOCK_EX | LOCK_NB) != 0 {
        print("Security Guardian already running. Exiting.")
        exit(0)
    }
}

let auditLogPath = "\(stateDir)/security_audit.jsonl"
func appendAudit(type: String, severity: String, method: String, action: String) {
    let fmt = ISO8601DateFormatter()
    let nowStr = fmt.string(from: Date())
    let line = "{\"timestamp\":\"\(nowStr)\",\"event_type\":\"\(type)\",\"severity\":\"\(severity)\",\"source\":\"MACOS_UNLOCK\",\"details\":{\"method\":\"\(method)\"},\"action_taken\":\"\(action)\"}\n"
    if let data = line.data(using: .utf8) {
        if FileManager.default.fileExists(atPath: auditLogPath) {
            if let fileHandle = FileHandle(forWritingAtPath: auditLogPath) {
                fileHandle.seekToEndOfFile()
                fileHandle.write(data)
                fileHandle.closeFile()
            }
        } else {
            try? data.write(to: URL(fileURLWithPath: auditLogPath))
        }
    }
}

class SecurityGuardian {
    init() {
        DistributedNotificationCenter.default().addObserver(
            self,
            selector: #selector(onScreenUnlocked),
            name: NSNotification.Name("com.apple.screenIsUnlocked"),
            object: nil
        )
        print("Orion Security Guardian initialized and listening for unlock events...")
    }

    @objc func onScreenUnlocked(note: Notification) {
        let df = DateFormatter()
        df.timeZone = TimeZone(identifier: "Asia/Kolkata")
        df.dateFormat = "hh:mm:ss a"
        let timeStr = df.string(from: Date())
        print("\n[\(timeStr)] [GUARDIAN] Screen unlock event detected. Evaluating authentication evidence...")

        // Delay 1.5 seconds for log flush
        DispatchQueue.global().asyncAfter(deadline: .now() + 1.5) {
            self.evaluateAuthentication(timeStr: timeStr)
        }
    }

    func evaluateAuthentication(timeStr: String) {
        // Query recent Darwin authentication logs for Touch ID or biometric events
        let logProc = Process()
        logProc.executableURL = URL(fileURLWithPath: "/usr/bin/log")
        logProc.arguments = [
            "show",
            "--predicate", "(process == \"coreauthd\" or process == \"BiometricKit\" or senderImagePath CONTAINS \"pam_tid.so\") and (eventMessage CONTAINS \"verifySEP\" or eventMessage CONTAINS \"BKActiveOperationNotification\" or eventMessage CONTAINS \"TouchID\" or eventMessage CONTAINS \"Biometric\")",
            "--last", "8s",
            "--style", "ndjson"
        ]
        let pipe = Pipe()
        logProc.standardOutput = pipe
        try? logProc.run()
        logProc.waitUntilExit()

        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        let output = String(data: data, encoding: .utf8) ?? ""

        let hasTouchID = output.contains("verifySEP") ||
                         output.contains("BKActiveOperationNotification") ||
                         output.contains("TouchID") ||
                         output.contains("Biometric")

        if hasTouchID {
            print("[\(timeStr)] [GUARDIAN] Biometric verification confirmed (Touch ID). Status: TRUSTED.")
            appendAudit(type: "AUTHENTICATION", severity: "INFO", method: "TOUCH_ID", action: "ALLOW")
        } else {
            print("[\(timeStr)] [GUARDIAN ALERT] Screen unlocked via PASSWORD (no Touch ID). Status: SUSPICIOUS.")
            appendAudit(type: "AUTHENTICATION", severity: "WARNING", method: "PASSWORD", action: "LOG_LOCAL")
        }
    }
}

let guardian = SecurityGuardian()
RunLoop.main.run()
