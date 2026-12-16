import Cocoa
import FlutterMacOS

private final class ScopedBookmarkStore {
  private let lock = NSLock()
  private var urls: [String: URL] = [:]

  deinit {
    releaseAll()
  }

  func retain(_ url: URL) {
    lock.lock()
    defer { lock.unlock() }
    let key = url.path
    if let existing = urls[key] {
      if existing == url { return }
      existing.stopAccessingSecurityScopedResource()
    }
    _ = url.startAccessingSecurityScopedResource()
    urls[key] = url
  }

  func release(path: String) {
    lock.lock()
    let url = urls.removeValue(forKey: path)
    lock.unlock()
    url?.stopAccessingSecurityScopedResource()
  }

  func releaseAll() {
    lock.lock()
    let values = Array(urls.values)
    urls.removeAll()
    lock.unlock()
    for url in values {
      url.stopAccessingSecurityScopedResource()
    }
  }
}

class MainFlutterWindow: NSWindow {
  private let scopedBookmarks = ScopedBookmarkStore()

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

  override func close() {
    scopedBookmarks.releaseAll()
    super.close()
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
        scopedBookmarks.retain(url)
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
          // Non-sandboxed / dev builds cannot create security-scoped bookmarks;
          // still return the chosen path so folder picking keeps working.
          result([
            "path": url.path,
            "bookmark": "",
          ])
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
        scopedBookmarks.retain(url)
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
        scopedBookmarks.release(path: path)
      } else {
        scopedBookmarks.releaseAll()
      }
      result(nil)

    default:
      result(FlutterMethodNotImplemented)
    }
  }
}
