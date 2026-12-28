import Foundation
import Vision
import ImageIO

// Decode explicitly so Vision receives a CGImage, independent of input extension.
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = false
for path in CommandLine.arguments.dropFirst() {
    do {
        try autoreleasepool {
            guard let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL,nil),
                  let image = CGImageSourceCreateImageAtIndex(source,0,nil) else { exit(2) }
            try VNImageRequestHandler(cgImage:image).perform([request])
            let words = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
            print(String(data: try JSONEncoder().encode(words), encoding: .utf8)!)
        }
    } catch {
        let e = error as NSError
        FileHandle.standardError.write(Data("Vision error \(e.domain) \(e.code)\n".utf8))
        exit(1)
    }
}
