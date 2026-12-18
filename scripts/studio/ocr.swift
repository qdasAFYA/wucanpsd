import Vision
import Foundation
let url = URL(fileURLWithPath: CommandLine.arguments[1])
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = ["zh-Hans","en-US","zh-Hant"]
request.usesLanguageCorrection = false
request.minimumTextHeight = 0.007
try VNImageRequestHandler(url: url).perform([request])
var rows = [[String:Any]]()
for r in (request.results ?? []).prefix(512) {
    guard let c = r.topCandidates(1).first else {continue}
    let b = r.boundingBox
    rows.append(["text": String(c.string.prefix(2048)), "confidence": c.confidence,
                 "box":[b.minX,1-b.maxY,b.maxX,1-b.minY].map{Int(($0*1000).rounded())}])
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: rows))
