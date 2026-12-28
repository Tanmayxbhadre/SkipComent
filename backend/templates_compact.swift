import Foundation
import CoreText
import CoreGraphics

// Generate small binary templates without a Python imaging dependency.
let w = 640, h = 64
for line in try String(contentsOfFile: "backend/catalog.tsv", encoding: .utf8).split(separator: "\n") {
    let fields = line.split(separator: "\t", omittingEmptySubsequences: false)
    guard fields.count > 4 else { continue }
    let words = Set([String(fields[0]), String(fields[1]).replacingOccurrences(of: "www.", with: "")]
                    + fields[4].split(separator: "|").map(String.init))
    for word in words.sorted() where word.count >= 3 && !word.contains(" ") && word.utf8.count == word.count {
        for name in ["Menlo", "Helvetica", "Helvetica-Bold", "ArialMT", "Courier"] {
            for size: CGFloat in [20, 25, 32] {
                let font = CTFontCreateWithName(name as CFString, size, nil)
                for variant in Set([word, word.lowercased(), word.uppercased()]).sorted() {
                    guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8,
                        bytesPerRow: w, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0),
                        let ptr = ctx.data else { continue }
                    let attrs: [NSAttributedString.Key: Any] = [
                        .init(kCTFontAttributeName as String): font,
                        .init(kCTForegroundColorAttributeName as String): CGColor(gray: 1, alpha: 1)]
                    ctx.textPosition = CGPoint(x: 2, y: 15)
                    CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: variant, attributes: attrs)), ctx)
                    let pixels = ptr.assumingMemoryBound(to: UInt8.self)
                    var left = w, right = -1, top = h, bottom = -1
                    for y in 0..<h {
                        for x in 0..<w where pixels[y*w+x] > 120 {
                            left = min(left, x); right = max(right, x)
                            top = min(top, y); bottom = max(bottom, y)
                        }
                    }
                    guard right >= left && bottom >= top else { continue }
                    let width = right-left+1, height = bottom-top+1
                    var bits = [UInt8](repeating: 0, count: 288)
                    for y in 0..<24 {
                        for x in 0..<96 {
                            let sy = top + Int((Double(y)+0.5)*Double(height)/24)
                            let sx = left + Int((Double(x)+0.5)*Double(width)/96)
                            let i = y*96+x
                            if pixels[sy*w+sx] > 120 { bits[i/8] |= UInt8(1 << (i%8)) }
                        }
                    }
                    let entry: [String: Any] = ["word": word, "ratio": Double(width)/Double(height),
                                                "bits": Data(bits).base64EncodedString()]
                    let data = try JSONSerialization.data(withJSONObject: entry)
                    print(String(decoding: data, as: UTF8.self))
                }
            }
        }
    }
}
