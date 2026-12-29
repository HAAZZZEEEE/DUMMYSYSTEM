// A native-only password editor. The parent process gets an exit code, never a password.
import AppKit
import LocalAuthentication
import Security

struct Login: Decodable {
    let address: String
    let port: Int
    let user: String
    var endpoint: String { "\(user)@\(address):\(port)" }
    var valid: Bool {
        return (1...65535).contains(port) &&
            address.range(of: #"^[A-Za-z0-9][A-Za-z0-9._:-]{0,252}\z"#, options: .regularExpression) != nil &&
            user.range(of: #"^[A-Za-z0-9_][A-Za-z0-9_.@-]{0,127}\z"#, options: .regularExpression) != nil
    }
    private var query: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: "mindie-ssh:\(address):\(port)",
         kSecAttrAccount as String: user]
    }
    func status() -> OSStatus {
        var search = query
        search[kSecReturnAttributes as String] = true
        let context = LAContext()
        context.interactionNotAllowed = true
        search[kSecUseAuthenticationContext as String] = context
        return SecItemCopyMatching(search as CFDictionary, nil)
    }
    func save(_ value: String, replacing: Bool) -> OSStatus {
        guard !value.isEmpty && valid else { return errSecParam }
        let update = [kSecValueData as String: Data(value.utf8)]
        if replacing {
            return SecItemUpdate(query as CFDictionary, update as CFDictionary)
        }
        return SecItemAdd(query.merging(update) { _, v in v } as CFDictionary, nil)
    }
    func show() {
        var search = query
        search[kSecReturnData as String] = true
        var item: CFTypeRef?
        guard SecItemCopyMatching(search as CFDictionary, &item) == errSecSuccess,
              let data = item as? Data, let value = String(data: data, encoding: .utf8) else { exit(4) }
        let prompt = dialog("SSH 登录密码", "切换窗口或 20 秒后自动关闭。")
        let text = NSTextField(wrappingLabelWithString: value)
        text.font = .monospacedSystemFont(ofSize: 15, weight: .medium)
        text.lineBreakMode = .byCharWrapping
        text.preferredMaxLayoutWidth = 330
        text.frame.size = NSSize(width: 330, height: max(32, text.fittingSize.height))
        text.isSelectable = true
        prompt.accessoryView = text
        prompt.addButton(withTitle: "关闭")
        let hide = {
            text.stringValue = ""
            NSApp.abortModal()
            prompt.window.orderOut(nil)
        }
        let observer = NotificationCenter.default.addObserver(
            forName: NSApplication.didResignActiveNotification, object: NSApp, queue: .main
        ) { _ in hide() }
        let timer = Timer(timeInterval: 20, repeats: false) { _ in hide() }
        RunLoop.main.add(timer, forMode: .common)
        prompt.runModal()
        timer.invalidate()
        NotificationCenter.default.removeObserver(observer)
        text.stringValue = ""
    }
    func dialog(_ title: String, _ hint: String) -> NSAlert {
        let prompt = NSAlert()
        prompt.messageText = title
        prompt.informativeText = "\(endpoint)\n\(hint)"
        prompt.window.sharingType = .none
        prompt.window.level = .floating
        return prompt
    }
    func edit(replacing: Bool) {
        let title = replacing ? "更新本机密码" : "保存 SSH 密码"
        let prompt = dialog(title, "仅存入这台 Mac 的钥匙串，不修改服务器。")
        let input = NSSecureTextField(frame: NSRect(x: 0, y: 0, width: 330, height: 30))
        input.placeholderString = "输入这台机器的系统登录密码"
        input.setAccessibilityLabel("SSH 密码")
        input.isAutomaticTextCompletionEnabled = false
        prompt.accessoryView = input
        prompt.window.initialFirstResponder = input
        prompt.addButton(withTitle: replacing ? "确认更新" : "保存到钥匙串")
        prompt.addButton(withTitle: "取消")
        guard prompt.runModal() == .alertFirstButtonReturn else { exit(3) }
        let result = save(input.stringValue, replacing: replacing)
        input.stringValue = ""
        guard result == errSecSuccess else { exit(result == errSecDuplicateItem ? 5 : 4) }
    }
}

#if !LOGIN_TEST
let args = CommandLine.arguments
guard args.count == 2, ["status", "add", "update", "show"].contains(args[1]),
      let targets = try? JSONDecoder().decode([Login].self, from: FileHandle.standardInput.readDataToEndOfFile()),
      let login = targets.first, targets.allSatisfy({ $0.valid }),
      targets.count == 1 || (args[1] == "add" && targets.count <= 50) else { exit(4) }

if args[1] == "status" {
    switch login.status() {
    case errSecSuccess: exit(0)
    case errSecItemNotFound: exit(2)
    default: exit(4)
    }
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
app.finishLaunching()
app.activate(ignoringOtherApps: true)
if args[1] == "add" {
    for target in targets {
        guard target.status() == errSecItemNotFound else { exit(5) }
        target.edit(replacing: false)
    }
    exit(0)
}
let auth = LAContext()
let reason = (args[1] == "show" ? "查看 " : "更新 ") + login.endpoint + " 的本机 SSH 密码"
auth.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: reason) { success, _ in
    DispatchQueue.main.async {
        guard success else { exit(3) }
        app.activate(ignoringOtherApps: true)
        if args[1] == "show" { login.show() } else { login.edit(replacing: true) }
        exit(0)
    }
}
app.run()
#endif
