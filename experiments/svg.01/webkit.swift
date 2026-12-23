// SVG.01: opens the pages of browser_pages.py in WKWebView, the engine of Safari on this system.
//   swiftc -O webkit.swift -o webkit && ./webkit OUT      writes OUT/webkit.json, OUT/webkit/*.png
// Non-persistent data store; nothing is installed and no setting of Safari is changed.
import AppKit
import WebKit

let out = URL(fileURLWithPath: CommandLine.arguments[1])
let shots = out.appendingPathComponent("webkit")
try FileManager.default.createDirectory(at: shots, withIntermediateDirectories: true)
let pages = try JSONSerialization.jsonObject(with: Data(contentsOf: out.appendingPathComponent("pages.json"))) as! [String: Any]
let variants = Set(pages.keys.filter { $0.hasSuffix("-img") }.map { String($0.dropLast(4)) })
var queue = pages.keys.sorted().map { $0 + ".html" } + variants.sorted().map { $0 + "-standalone.svg" }
var results: [String: Any] = [:]

final class Driver {
    let view: WKWebView
    init() {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        view = WKWebView(frame: NSRect(x: 0, y: 0, width: 820, height: 1140), configuration: configuration)
    }
    func next() {
        guard !queue.isEmpty else { finish(); return }
        let file = queue.removeFirst(), url = out.appendingPathComponent(file)
        view.evaluateJavaScript("window.svgAudit = null") { _, _ in }
        view.loadFileURL(url, allowingReadAccessTo: out)
        poll(file, 0)
    }
    func poll(_ file: String, _ tries: Int) {
        let standalone = file.hasSuffix(".svg")
        let ready = standalone
            ? "document.readyState === 'complete' && location.pathname.endsWith('\(file)') ? JSON.stringify({fonts: [...document.fonts].map(f => f.status), root: document.documentElement.tagName, links: document.querySelectorAll('a').length}) : null"
            : "location.pathname.endsWith('/\(file)') && window.svgAudit ? JSON.stringify(window.svgAudit) : null"
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.04) {
            self.view.evaluateJavaScript(ready) { value, _ in
                let name = String(file.split(separator: ".")[0])
                if let text = value as? String {
                    results[name] = try! JSONSerialization.jsonObject(with: Data(text.utf8))
                } else if tries < 250 { self.poll(file, tries + 1); return } else { results[name] = "timeout" }
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
                    let configuration = WKSnapshotConfiguration()
                    configuration.afterScreenUpdates = true
                    self.view.takeSnapshot(with: configuration) { image, _ in
                        if let image, let tiff = image.tiffRepresentation, let bitmap = NSBitmapImageRep(data: tiff) {
                            try! bitmap.representation(using: .png, properties: [:])!
                                .write(to: shots.appendingPathComponent(name + ".png"))
                        }
                        self.next()
                    }
                }
            }
        }
    }
}
var drivers: [Driver] = []
var finished = 0
func finish() {
    finished += 1
    guard finished == drivers.count else { return }
    let version = Bundle(identifier: "com.apple.WebKit")?.infoDictionary?["CFBundleVersion"] ?? "?"
    let data = try! JSONSerialization.data(withJSONObject: ["engine": "WebKit \(version)", "pages": results],
                                           options: [.prettyPrinted, .sortedKeys])
    try! data.write(to: out.appendingPathComponent("webkit.json"))
    print("WebKit \(version)", results.count, "pages")
    exit(0)
}
let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
drivers = (0..<4).map { _ in Driver() }
drivers.forEach { $0.next() }
app.run()
