import Foundation
import CoreText
import CoreGraphics
// Render individual catalogue words into a local grayscale template bank.
let w=640,h=64
for line in try String(contentsOfFile:"backend/catalog.tsv",encoding:.utf8).split(separator:"\n") {
    let fields=line.split(separator:"\t", omittingEmptySubsequences:false)
    for word in Set([String(fields[0]),String(fields[1]).replacingOccurrences(of:"www.",with:"")]+fields[4].split(separator:"|").map(String.init)) where word.count>=3 && !word.contains(" ") && word.utf8.count==word.count {
        for name in ["Menlo","Helvetica","Helvetica-Bold","ArialMT","Courier"] {
            for size:CGFloat in [20,25,32] {
            let font=CTFontCreateWithName(name as CFString,size,nil)
            for variant in Set([word,word.lowercased(),word.uppercased()]) {
                let ctx=CGContext(data:nil,width:w,height:h,bitsPerComponent:8,bytesPerRow:w,space:CGColorSpaceCreateDeviceGray(),bitmapInfo:0)!
                let attrs:[NSAttributedString.Key:Any]=[.init(kCTFontAttributeName as String):font,.init(kCTForegroundColorAttributeName as String):CGColor(gray:1,alpha:1)]
                let s=NSAttributedString(string:variant,attributes:attrs)
                ctx.textPosition=CGPoint(x:2,y:15)
                CTLineDraw(CTLineCreateWithAttributedString(s),ctx)
                print(word,Data(bytes:ctx.data!,count:w*h).base64EncodedString())
            }
            }
        }
    }
}
