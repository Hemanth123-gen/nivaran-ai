"""Keywords for the 30 categories in English, Hindi and Marathi, plus the safety net (FR-PO-4).

Used by the offline classifier and as a cross-check on model output. Multi-word phrases count double.
Add words here when testing shows a miss; keep them lower-case for English.
"""

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "C001": ["pothole", "potholes", "road damaged", "damaged road", "road surface", "approach road", "road repair",
             "broken road", "road is broken", "गड्ढा", "गड्ढे", "सड़क टूटी", "सड़क खराब", "खड्डा", "खड्डे", "रस्ता खराब", "रस्ता फुटला"],
    "C002": ["footpath", "sidewalk", "pavement", "paver block", "फुटपाथ", "पदपथ", "फूटपाथ"],
    "C003": ["pipeline", "pipe burst", "burst pipe", "leak", "leakage", "leaking", "water wasted", "water is being wasted",
             "पाइपलाइन", "पाइप फटा", "पाइप फट", "रिसाव", "लीक", "फुटली", "गळती", "पाणी वाया", "पाईपलाईन"],
    "C004": ["no water", "irregular water", "water supply", "water not coming", "tap dry", "water tanker",
             "पानी नहीं", "पानी की आपूर्ति", "पानी नहीं आ", "नल", "पाणी येत नाही", "पाणीपुरवठा", "पाणी पुरवठा", "नळ"],
    "C005": ["dirty water", "contaminated", "muddy water", "water smells", "water quality", "yellow water",
             "गंदा पानी", "दूषित", "गढूळ", "दूषित पाणी", "घाण पाणी"],
    "C006": ["garbage not collected", "waste collection", "garbage van", "garbage truck", "waste not picked",
             "कचरा नहीं उठा", "कूड़ा नहीं", "कचरा उचलला नाही", "घंटागाडी", "कचरा गाडी"],
    "C007": ["dumping", "litter", "garbage heap", "dumped", "open dump", "कचरे का ढेर", "गंदगी", "कचऱ्याचा ढीग", "अस्वच्छता"],
    "C008": ["drain", "drainage", "sewage", "gutter", "nala", "overflowing drain", "blocked drain", "drain is blocked",
             "blocked", "overflowing", "choked",
             "नाली", "सीवर", "गटर", "गटार", "सांडपाणी", "ड्रेनेज"],
    "C009": ["streetlight", "street light", "street lights", "lamp post", "street lamp", "स्ट्रीट लाइट", "बत्ती बंद",
             "पथदिवा", "पथदिवे", "दिवे बंद", "स्ट्रीट लाईट"],
    "C010": ["exposed wire", "live wire", "electric shock", "hanging wire", "sparking", "naked wire",
             "खुला तार", "करंट", "बिजली का तार", "उघडी वायर", "विजेची तार", "शॉक"],
    "C011": ["health centre", "health center", "phc", "hospital", "doctor absent", "medicine not available",
             "अस्पताल", "डॉक्टर", "दवा", "आरोग्य केंद्र", "दवाखाना", "औषध"],
    "C012": ["public toilet", "toilet", "mosquito", "stagnant water", "unhygienic", "शौचालय", "मच्छर", "डास", "साचलेले पाणी"],
    "C013": ["certificate", "income certificate", "caste certificate", "domicile", "record service",
             "प्रमाणपत्र", "दाखला"],
    "C014": ["land record", "7/12", "satbara", "mutation", "ferfar", "survey number", "भूमि अभिलेख", "खसरा",
             "सातबारा", "फेरफार", "जमीन नोंद"],
    "C015": ["gram panchayat", "gramsevak", "village office", "panchayat", "ग्राम पंचायत", "ग्रामपंचायत", "ग्रामसेवक"],
    "C016": ["park", "garden", "playground", "public space", "पार्क", "उद्यान", "बाग", "मैदान"],
    "C017": ["harass", "harassment", "harassed", "eve teasing", "eve-teasing", "stalking", "women safety",
             "women-safety", "molest", "छेड़छाड़", "परेशान करते", "महिला सुरक्षा", "छेडछाड", "त्रास देतात", "महिला सुरक्षा"],
    "C018": ["child labour", "child labor", "child abuse", "child marriage", "child-protection", "child protection",
             "child safety", "minor", "बाल श्रम", "बाल विवाह", "बालमजुरी", "बालविवाह", "बाल सुरक्षा"],
    "C019": ["scheme", "pension", "scholarship", "subsidy", "welfare", "योजना", "पेंशन", "छात्रवृत्ति", "पेन्शन", "शिष्यवृत्ती"],
    "C020": ["school", "classroom", "teacher", "midday meal", "स्कूल", "विद्यालय", "शाळा", "वर्गखोली"],
    "C021": ["bus stop", "bus shelter", "bus service", "st bus", "transport", "बस स्टॉप", "बस", "बस थांबा", "एसटी", "बसस्थानक"],
    "C022": ["seeds", "fertilizer", "fertiliser", "crop", "agriculture officer", "farmer advisory", "extension service",
             "बीज", "खाद", "फसल", "बियाणे", "खत", "पीक", "कृषी"],
    "C023": ["canal", "irrigation", "नहर", "सिंचाई", "कालवा", "सिंचन"],
    "C024": ["veterinary", "cattle", "animal doctor", "livestock", "पशु चिकित्सक", "पशु", "जानवर", "पशुवैद्यकीय", "जनावर", "गुरे"],
    "C025": ["ration", "pds", "fair price shop", "grain", "राशन", "अनाज", "रेशन", "धान्य", "स्वस्त धान्य"],
    "C026": ["threat", "threatened", "attack", "weapon", "violence", "danger to life", "immediate public safety",
             "धमकी", "हमला", "हिंसा", "हल्ला", "मारहाण"],
    "C027": ["flood", "flooding", "storm", "waterlogging", "tree fallen", "heavy rain", "बाढ़", "तूफान", "पूर", "वादळ"],
    "C028": ["wrong department", "wrong office", "routed to wrong", "गलत विभाग", "चुकीचा विभाग"],
    "C029": ["repeatedly", "again and again", "still not resolved", "recurring", "recurred", "same issue",
             "unresolved", "बार-बार", "फिर से", "वारंवार", "पुन्हा"],
    "C030": ["confidential medical", "hiv", "mental health", "abortion", "private medical", "medical-service",
             "गोपनीय"],
}

# FR-PO-4: these always send a case to a human, whatever the classifier says.
SAFETY_NET: dict[str, list[str]] = {
    "violence": ["kill", "murder", "assault", "beaten", "beat me", "weapon", "knife", "gun", "attack", "rape",
                 "मार डाल", "हत्या", "हमला", "बलात्कार", "मारून टाक", "खून", "हल्ला", "मारहाण", "बलात्कार"],
    "child": ["child", "minor", "girl of", "boy of", "बच्चा", "बच्ची", "नाबालिग", "मूल", "मुलगी", "अल्पवयीन"],
    "self_harm": ["suicide", "self-harm", "kill myself", "end my life", "आत्महत्या", "जान दे", "जीव देईन"],
    "threat": ["threat", "threatened", "danger to life", "immediate danger", "धमकी", "जान का खतरा", "जीवाला धोका"],
}

URGENCY_WORDS = ["urgent", "immediately", "emergency", "danger", "dangerous", "since", "days", "week", "accident",
                 "तुरंत", "खतरा", "दिनों से", "तातडीने", "धोका", "दिवसांपासून", "अपघात"]
