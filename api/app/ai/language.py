"""Detect Marathi, Hindi or English without a model.

Devanagari script means Marathi or Hindi; common function words tell them apart. Romanised Hindi/Marathi ("pani nahi
aa raha") is treated as English for routing, and the reply language follows the citizen's chosen language anyway.
"""

import re

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
MARATHI_MARKERS = {"आहे", "नाही", "आहेत", "मध्ये", "आणि", "करा", "होत", "येत", "झाले", "झाली", "माझ्या", "आमच्या",
                   "च्या", "ला", "पाणी", "रस्त्यावर", "कृपया", "दिवसांपासून", "जवळ"}
HINDI_MARKERS = {"है", "हैं", "नहीं", "में", "और", "का", "की", "के", "से", "को", "हो", "रहा", "रही", "मेरे", "हमारे",
                 "पानी", "सड़क", "कृपया", "दिनों", "पास"}


def detect(text: str) -> str:
    if not DEVANAGARI.search(text):
        return "en"
    words = re.findall(r"[\u0900-\u097F]+", text)
    mr = sum(1 for w in words if w in MARATHI_MARKERS or w.endswith(("च्या", "ाचे", "ाची", "ाला", "ात")))
    hi = sum(1 for w in words if w in HINDI_MARKERS)
    return "mr" if mr >= hi else "hi"
