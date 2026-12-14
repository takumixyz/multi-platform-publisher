import Cocoa
import FlutterMacOS

class MainFlutterWindow: NSWindow {
  private var activeScopedUrls: [String: URL] = [:]

  override func awakeFromNib() {
    let flutterViewController = FlutterViewController()
    let windowFrame = self.frame
    self.contentViewController = flutterViewController
    self.setFrame(windowFrame, display: true)

    let bookmarkChannel = FlutterMethodChannel(
      name: "com.takumixyz.multiPlatformPublisher/bookmarks",
      binaryMessenger: flutterViewController.engine.binaryMessenger
    )
    bookmarkChannel.setMethodCallHandler { [weak self] call, result in
      guard let self = self else {
        result(FlutterError(code: "DISPOSED", message: "Window released", details: nil))
        return
      }
      self.handleBookmarkCall(call, result: result)
    }

    RegisterGeneratedPlugins(registry: flutterViewController)

    super.awakeFromNib()
  }

  deinit {
    stopAllScopedAccess()
  }

  override func close() {
    stopAllScopedAccess()
    super.close()
  }

  private func stopAllScopedAccess() {
    for url in activeScopedUrls.values {
      url.stopAccessingSecurityScopedResource()
    }
    activeScopedUrls.removeAll()
  }

  private func retainScopedUrl(_ url: URL) {
    let key = url.path
    if let existing = activeScopedUrls[key], existing != url {
      existing.stopAccessingSecurityScopedResource()
    }
    if activeScopedUrls[key] == nil {
      _ = url.startAccessingSecurityScopedResource()
      activeScopedUrls[key] = url
    }
  }

  private func handleBookmarkCall(_ call: FlutterMethodCall, result: @escaping FlutterResult) {
    let args = call.arguments as? [String: Any]
    switch call.method {
    case "pickFolderWithBookmark":
      let panel = NSOpenPanel()
      panel.canChooseDirectories = true
      panel.canChooseFiles = false
      panel.allowsMultipleSelection = false
      panel.canCreateDirectories = true
      if let prompt = args?["prompt"] as? String, !prompt.isEmpty {
        panel.message = prompt
      }
      if panel.runModal() == .OK, let url = panel.url {
        retainScopedUrl(url)
        do {
          let data = try url.bookmarkData(
            options: [.withSecurityScope],
            includingResourceValuesForKeys: nil,
            relativeTo: nil
          )
          result([
            "path": url.path,
            "bookmark": data.base64EncodedString(),
          ])
        } catch {
          result(FlutterError(
            code: "BOOKMARK_CREATE_FAILED",
            message: error.localizedDescription,
            details: nil
          ))
        }
      } else {
        result(nil)
      }

    case "resolveBookmark":
      guard let raw = args?["bookmark"] as? String,
            let data = Data(base64Encoded: raw) else {
        result(FlutterError(
          code: "INVALID_BOOKMARK",
          message: "Missing or invalid base64 bookmark",
          details: nil
        ))
        return
      }
      do {
        var isStale = false
        let url = try URL(
          resolvingBookmarkData: data,
          options: [.withSecurityScope],
          relativeTo: nil,
          bookmarkDataIsStale: &isStale
        )
        retainScopedUrl(url)
        var outBookmark = raw
        if isStale {
          let fresh = try url.bookmarkData(
            options: [.withSecurityScope],
            includingResourceValuesForKeys: nil,
            relativeTo: nil
          )
          outBookmark = fresh.base64EncodedString()
        }
        result([
          "path": url.path,
          "stale": isStale,
          "bookmark": outBookmark,
        ])
      } catch {
        result(FlutterError(
          code: "BOOKMARK_RESOLVE_FAILED",
          message: error.localizedDescription,
          details: nil
        ))
      }

    case "stopAccessing":
      if let path = args?["path"] as? String, !path.isEmpty {
        if let url = activeScopedUrls.removeValue(forKey: path) {
          url.stopAccessingSecurityScopedResource()
        }
      } else {
        stopAllScopedAccess()
      }
      result(nil)

    default:
      result(FlutterMethodNotImplemented)
    }
  }
}
