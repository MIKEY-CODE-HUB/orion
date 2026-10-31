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
let ownerStatePath = "\(stateDir)/owner_telegram.json"
let challengePath = "\(stateDir)/auth_challenge.json"
let botToken = "9265732439:AAG70lXuUq6g-JguAZpXXoHSWvV2FngZeEQ"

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

func getOwnerChatId() -> Int64? {
    guard let data = try? Data(contentsOf: URL(fileURLWithPath: ownerStatePath)),
          let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
          let chatId = json["owner_chat_id"] as? Int64 else {
        return nil
    }
    return chatId
}

func lockMacNow() {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/usr/bin/pmset")
    p.arguments = ["displaysleepnow"]
    try? p.run()
}

func sendTelegramAlert(chatId: Int64, challengeId: String, timeStr: String) {
    let url = URL(string: "https://api.telegram.org/bot\(botToken)/sendMessage")!
    var req = URLRequest(url: url)
    req.httpMethod = "POST"
    req.setValue("application/json", forHTTPHeaderField: "Content-Type")

    let text = "🚨 *ORION SECURITY GUARDIAN ALERT*\n\nSir, your Mac has just been unlocked using an *account password* rather than Touch ID.\n\n🕒 *Time:* \(timeStr)\n\n*Was this you?*"
    let body: [String: Any] = [
        "chat_id": chatId,
        "text": text,
        "parse_mode": "Markdown",
        "reply_markup": [
            "inline_keyboard": [
                [
                    ["text": "✅ Yes, it was me", "callback_data": "auth_yes:\(challengeId)"],
                    ["text": "🔒 NO, LOCK MAC NOW", "callback_data": "auth_no:\(challengeId)"]
                ]
            ]
        ]
    ]

    req.httpBody = try? JSONSerialization.data(withJSONObject: body)
    URLSession.shared.dataTask(with: req).resume()
}

func sendTelegramMessage(chatId: Int64, text: String) {
    let url = URL(string: "https://api.telegram.org/bot\(botToken)/sendMessage")!
    var req = URLRequest(url: url)
    req.httpMethod = "POST"
    req.setValue("application/json", forHTTPHeaderField: "Content-Type")
    let body: [String: Any] = [
        "chat_id": chatId,
        "text": text,
        "parse_mode": "Markdown"
    ]
    req.httpBody = try? JSONSerialization.data(withJSONObject: body)
    URLSession.shared.dataTask(with: req).resume()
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
            appendAudit(type: "AUTHENTICATION", severity: "WARNING", method: "PASSWORD", action: "CHALLENGE_DISPATCHED")

            guard let chatId = getOwnerChatId() else {
                print("[\(timeStr)] [GUARDIAN] Owner chat ID not yet cached. Skipping remote challenge.")
                return
            }

            let challengeId = UUID().uuidString
            let challengeData: [String: Any] = [
                "status": "PENDING",
                "challenge_id": challengeId,
                "cid": challengeId,
                "timestamp": Date().timeIntervalSince1970
            ]
            if let d = try? JSONSerialization.data(withJSONObject: challengeData) {
                try? d.write(to: URL(fileURLWithPath: challengePath))
            }

            sendTelegramAlert(chatId: chatId, challengeId: challengeId, timeStr: timeStr)

            // Monitor challenge status asynchronously without destructive auto-lock
            DispatchQueue.global().async {
                self.monitorChallenge(challengeId: challengeId, chatId: chatId)
            }
        }
    }

    func monitorChallenge(challengeId: String, chatId: Int64) {
        let silencePath = "\(stateDir)/alerts_silenced.json"
        for _ in 0..<60 {
            Thread.sleep(forTimeInterval: 1.0)

            // Check if alerts were silenced by owner
            if let silData = try? Data(contentsOf: URL(fileURLWithPath: silencePath)),
               let silJson = try? JSONSerialization.jsonObject(with: silData) as? [String: Any],
               let until = silJson["silenced_until"] as? Double,
               Date().timeIntervalSince1970 < until {
                print("[GUARDIAN] Owner silenced alerts. Challenge resolved.")
                return
            }

            if let data = try? Data(contentsOf: URL(fileURLWithPath: challengePath)),
               let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let status = json["status"] as? String {
                let cid = (json["cid"] as? String) ?? (json["challenge_id"] as? String) ?? ""
                let time = (json["time"] as? Double) ?? (json["timestamp"] as? Double) ?? 0

                if status == "CONFIRMED_BY_OWNER" {
                    if cid == challengeId || (Date().timeIntervalSince1970 - time < 120) {
                        print("[GUARDIAN] Challenge confirmed by Sir Mikey. Incident resolved.")
                        return
                    }
                } else if status == "REJECTED_LOCK_IMMEDIATELY" {
                    print("[GUARDIAN] Challenge rejected by Sir! Locking Mac.")
                    lockMacNow()
                    return
                }
            }
        }

        // Non-destructive timeout: log warning and notify without disruptive display sleep
        print("[GUARDIAN TIMEOUT] Challenge timed out after 60s. Logging warning without disruptive sleep.")
        appendAudit(type: "AUTHENTICATION", severity: "WARNING", method: "PASSWORD_UNCONFIRMED", action: "TIMEOUT_LOGGED")
        sendTelegramMessage(
            chatId: chatId,
            text: "🕒 *SECURITY GUARDIAN NOTICE*: Unlock challenge expired without response, Sir. System remains active. Use /lock remotely anytime if this was unauthorized."
        )
    }
}

let guardian = SecurityGuardian()
RunLoop.main.run()
