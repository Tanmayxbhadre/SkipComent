"""Bounded intent and feature expansion. Never emit a product from an intent."""
import re
RULES=[
 (r'presentation|ppt\b|प्रेझेंटेशन|प्रेजेंटेशन|slide deck','presentation slides'),
 (r'resume|résumé|cv\b|रिज्यूमे|बायोडाटा','resume templates'),
 (r'(?:video|वीडियो|व्हिडिओ).{0,24}(?:edit|कट|एडिट)|edit.{0,10}video','video edit'),
 (r'(?:remove|erase|delete|hat[aá]|हटा|काढ).{0,35}(?:object|people|person|वस्तू|आदमी)|(?:object|person|वस्तू).{0,30}(?:erase|hata|काढ)','remove objects erase'),
 (r'photos?|image|तस्वीर|फोटो','photo'),
 (r'(?:screen|स्क्रीन).{0,12}(?:record|capture|रिकॉर्ड)','screen recording scenes'),
 (r'(?:coding|code).{0,20}(?:course|learn|sikh|सीख)','coding curriculum'),
 (r'(?:chess|शतरंज|बुद्धिबळ)','chess puzzles'),
 (r'(?:website|site).{0,18}(?:build|ban[aव]|बन)','website builder design'),
]
def expand(s):
    return ' '.join(phrase for pattern,phrase in RULES if re.search(pattern,s))
