import Foundation
import CoreText
import CoreGraphics
import ImageIO
let w=1440, h=800
let ctx=CGContext(data:nil,width:w,height:h,bitsPerComponent:8,bytesPerRow:0,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
ctx.setFillColor(red:0.07,green:0.08,blue:0.11,alpha:1)
ctx.fill(CGRect(x:0,y:0,width:w,height:h))
let font=CTFontCreateWithName("Menlo" as CFString,25,nil)
var y=h-60
while let line=readLine(), y>20 {
 let attrs:[NSAttributedString.Key:Any]=[.init(kCTFontAttributeName as String):font,.init(kCTForegroundColorAttributeName as String):CGColor(gray:0.96,alpha:1)]
 let s=NSAttributedString(string:String(line.prefix(92)),attributes:attrs)
 ctx.textPosition=CGPoint(x:35,y:y)
 CTLineDraw(CTLineCreateWithAttributedString(s),ctx)
 y-=36
}
let output=CGImageDestinationCreateWithURL(URL(fileURLWithPath:CommandLine.arguments[1]) as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(output,ctx.makeImage()!,nil)
CGImageDestinationFinalize(output)
