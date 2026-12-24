// Citizen-facing words in Marathi, Hindi and English. The officer console is in English.
export type Lang = "mr" | "hi" | "en";

const T = {
  heroTitle: { mr: "तुमची तक्रार, तुमच्या भाषेत", hi: "आपकी शिकायत, आपकी भाषा में", en: "Your complaint, in your language" },
  heroSub: {
    mr: "मराठी, हिंदी किंवा इंग्रजीत बोला किंवा लिहा. आम्ही ती योग्य विभागाकडे पाठवतो आणि तुम्हाला माहिती देत राहतो.",
    hi: "मराठी, हिंदी या अंग्रेज़ी में बोलिए या लिखिए। हम इसे सही विभाग तक पहुँचाते हैं और आपको जानकारी देते रहते हैं।",
    en: "Speak or type in Marathi, Hindi or English. We send it to the right department and keep you updated.",
  },
  tapToSpeak: { mr: "बोलण्यासाठी टॅप करा", hi: "बोलने के लिए टैप करें", en: "Tap to speak" },
  typeInstead: { mr: "टाइप करा", hi: "टाइप करें", en: "Type instead" },
  track: { mr: "तक्रारीची स्थिती पहा", hi: "शिकायत की स्थिति देखें", en: "Track a complaint" },
  consent: {
    mr: "तुमची माहिती फक्त ही तक्रार सोडवण्यासाठी वापरली जाते (DPDP कायदा 2023). तुम्ही नाव न देता तक्रार करू शकता.",
    hi: "आपकी जानकारी केवल इस शिकायत के समाधान के लिए उपयोग होती है (DPDP अधिनियम 2023)। आप गुमनाम रूप से शिकायत कर सकते हैं।",
    en: "Your details are used only to resolve this complaint (DPDP Act 2023). You can file anonymously.",
  },
  hello: { mr: "नमस्कार! तुमची समस्या सांगा.", hi: "नमस्ते! अपनी समस्या बताइए।", en: "Hello! Tell us about the problem." },
  placeholder: { mr: "मराठीत टाइप करा…", hi: "हिंदी में टाइप करें…", en: "Type your complaint…" },
  preparing: { mr: "तुमचा मसुदा तयार होत आहे…", hi: "आपका मसौदा तैयार हो रहा है…", en: "Preparing your draft…" },
  checkTitle: { mr: "तुमची तक्रार तपासा", hi: "अपनी शिकायत जाँचें", en: "Check your complaint" },
  aiDraft: {
    mr: "AI ने तुमच्या शब्दांवरून हा मसुदा तयार केला आहे. कृपया प्रत्येक माहिती तपासा.",
    hi: "AI ने आपके शब्दों से यह मसौदा बनाया है। कृपया हर जानकारी जाँचें।",
    en: "AI prepared this draft from your words. Please check each field.",
  },
  anonymous: { mr: "नाव न देता तक्रार करा", hi: "गुमनाम शिकायत करें", en: "File anonymously" },
  anonymousSub: { mr: "अधिकाऱ्यांना तुमचे नाव किंवा फोन दिसणार नाही", hi: "अधिकारी आपका नाम या फ़ोन नहीं देखेंगे", en: "Officers will not see your name or phone" },
  phone: { mr: "मोबाईल नंबर (अपडेटसाठी, ऐच्छिक)", hi: "मोबाइल नंबर (अपडेट के लिए, वैकल्पिक)", en: "Mobile number (for updates, optional)" },
  edit: { mr: "बदला", hi: "बदलें", en: "Edit" },
  confirm: { mr: "निश्चित करा व पाठवा", hi: "पुष्टि करें और भेजें", en: "Confirm & submit" },
  submitted: { mr: "तक्रार नोंदवली", hi: "शिकायत दर्ज हुई", en: "Complaint submitted" },
  fixedQ: { mr: "समस्या सुटली आहे का?", hi: "क्या समस्या हल हो गई?", en: "Is the problem fixed?" },
  confirmFix: { mr: "होय, सुटली", hi: "हाँ, हल हो गई", en: "Confirm fix" },
  dispute: { mr: "नाही, अजून आहे", hi: "नहीं, अभी भी है", en: "Dispute" },
  disputeSub: {
    mr: "आक्षेप घेतल्यास तक्रार पुन्हा उघडते आणि तुमच्या कारणासह अधिकाऱ्याकडे जाते.",
    hi: "आपत्ति करने पर शिकायत फिर से खुलती है और आपके कारण के साथ अधिकारी के पास जाती है।",
    en: "Disputing reopens the case and sends it back to an officer with your reason.",
  },
  send: { mr: "पाठवा", hi: "भेजें", en: "Send" },
} as const;

export type Key = keyof typeof T;
export const t = (key: Key, lang: Lang) => T[key][lang];
export const LANGS: { code: Lang; label: string; sub: string; bcp47: string }[] = [
  { code: "mr", label: "मराठी", sub: "Marathi", bcp47: "mr-IN" },
  { code: "hi", label: "हिंदी", sub: "Hindi", bcp47: "hi-IN" },
  { code: "en", label: "English", sub: "English", bcp47: "en-IN" },
];
