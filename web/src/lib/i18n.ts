import { LANGS, type Lang } from "./langs";

/** Interface text for the call screens, in the language the person speaks in the call.
 *  The person joining is often a grandparent who reads only Hindi or Bengali. */
const NAMES: Record<"en" | "hi" | "bn", Record<Lang, string>> = {
  en: { hi: "Hindi", bn: "Bengali", en: "English", ta: "Tamil", te: "Telugu", mr: "Marathi",
        gu: "Gujarati", kn: "Kannada", ml: "Malayalam", pa: "Punjabi", od: "Odia" },
  hi: { hi: "हिन्दी", bn: "बांग्ला", en: "अंग्रेज़ी", ta: "तमिल", te: "तेलुगु", mr: "मराठी",
        gu: "गुजराती", kn: "कन्नड़", ml: "मलयालम", pa: "पंजाबी", od: "ओड़िया" },
  bn: { hi: "হিন্দি", bn: "বাংলা", en: "ইংরেজি", ta: "তামিল", te: "তেলুগু", mr: "মারাঠি",
        gu: "গুজরাটি", kn: "কন্নড়", ml: "মালয়ালম", pa: "পাঞ্জাবি", od: "ওড়িয়া" },
};

const T = {
  en: {
    joinTitle: "Join the call",
    joinSub: "Pick the language you speak. You'll read everyone in it.",
    yourName: "Your name",
    iSpeak: "I speak",
    translateAs: "Translate me as",
    woman: "A woman",
    man: "A man",
    genderHint: "Hindi verbs change with who is speaking, and your translated voice matches",
    readAloud: "Read lines aloud to me",
    spokenIn: (l: string) => `Others are spoken in ${l}`,
    joinBtn: "Join call",
    orbHint: "Say something. The light follows your voice",
    micInsecure: "This browser can't open the microphone on this address. Open Setu over https.",
    micDenied: "Setu needs your microphone. Allow it in the browser bar, then reload.",
    mock: "Demo mode: captions are canned sample sentences, not what anyone says",
    voice: "voice",
    readingIn: (l: string) => `Reading in ${l}`,
    emptyFeed: (l: string) => `When someone speaks, their words appear here in ${l}`,
    leftCall: "Left the call",
    muted: "Muted",
    speaking: "Speaking",
    waitingFamily: "Waiting for your family",
    translating: "Translating",
    readingAloud: "Reading aloud",
    listening: "Listening",
    youMuted: "You are muted",
    youSpeaking: "You are speaking",
    you: "You",
    relayTranslating: (n: string) => `Translating for ${n}`,
    relayHearing: (n: string) => `${n} is hearing you`,
    relayBoth: (n: string) => `${n} is hearing you, translating the rest`,
    inviteSub: "Send them this link. They pick their own language when they join.",
    copyLink: "Copy link",
    copied: "Copied",
    mute: "Mute",
    unmute: "Unmute",
    voiceOn: "Reading aloud",
    voiceOff: "Read aloud",
    language: "Language",
    testClip: "Test clip",
    stopClip: "Stop clip",
    clipsHint: "Plays into the call as if you said it. A clip in another language switches your language to match.",
    leave: "Leave",
    photo: "Share a photo",
    photoReading: "Reading the photo",
    photoTag: "Photo",
    ended: "Call ended",
    endedSub: "The conversation is saved in past calls once everyone has left.",
    seeCall: "See this call",
    home: "Home",
    newCall: "Start a new call",
  },
  hi: {
    joinTitle: "कॉल में जुड़ें",
    joinSub: "आप जो भाषा बोलते हैं, वह चुनें। सबकी बातें आपको इसी भाषा में दिखेंगी।",
    yourName: "आपका नाम",
    iSpeak: "मेरी भाषा",
    translateAs: "मैं हूँ",
    woman: "महिला",
    man: "पुरुष",
    genderHint: "अनुवाद में क्रिया और आवाज़ इसी के हिसाब से होंगी",
    readAloud: "दूसरों की बातें मुझे सुनाएँ",
    spokenIn: (l: string) => `${l} में सुनाई देंगी`,
    joinBtn: "कॉल में जुड़ें",
    orbHint: "कुछ बोलिए। रोशनी आपकी आवाज़ के साथ चलेगी",
    micInsecure: "इस पते पर ब्राउज़र माइक नहीं खोल सकता। Setu को https पर खोलें।",
    micDenied: "Setu को आपका माइक चाहिए। ब्राउज़र में अनुमति दें, फिर पेज दोबारा खोलें।",
    mock: "डेमो मोड: ये पहले से तय वाक्य हैं, किसी की असली बात नहीं",
    voice: "आवाज़",
    readingIn: (l: string) => `${l} में पढ़ रहे हैं`,
    emptyFeed: (l: string) => `कोई बोलेगा तो उसकी बातें यहाँ ${l} में दिखेंगी`,
    leftCall: "कॉल छोड़ चुके",
    muted: "म्यूट",
    speaking: "बोल रहे हैं",
    waitingFamily: "परिवार का इंतज़ार",
    translating: "अनुवाद हो रहा है",
    readingAloud: "आवाज़ चल रही है",
    listening: "सुन रहे हैं",
    youMuted: "आपका माइक बंद है",
    youSpeaking: "आप बोल रहे हैं",
    you: "आप",
    relayTranslating: (n: string) => `${n} के लिए अनुवाद हो रहा है`,
    relayHearing: (n: string) => `${n} आपकी बात सुन रहे हैं`,
    relayBoth: (n: string) => `${n} आपकी बात सुन रहे हैं, आगे का अनुवाद हो रहा है`,
    inviteSub: "उन्हें यह लिंक भेजें। जुड़ते समय वे अपनी भाषा चुनेंगे।",
    copyLink: "लिंक कॉपी करें",
    copied: "कॉपी हो गया",
    mute: "म्यूट",
    unmute: "माइक चालू करें",
    voiceOn: "आवाज़ चालू",
    voiceOff: "आवाज़ बंद",
    language: "भाषा",
    testClip: "टेस्ट क्लिप",
    stopClip: "क्लिप रोकें",
    clipsHint: "यह कॉल में ऐसे चलेगी जैसे आपने कहा हो। दूसरी भाषा की क्लिप चुनने पर आपकी भाषा भी बदल जाएगी।",
    leave: "कॉल छोड़ें",
    photo: "फ़ोटो भेजें",
    photoReading: "फ़ोटो पढ़ी जा रही है",
    photoTag: "फ़ोटो",
    ended: "कॉल खत्म हुई",
    endedSub: "सबके जाने के बाद बातचीत पिछली कॉल में सहेज ली जाती है।",
    seeCall: "यह कॉल देखें",
    home: "होम",
    newCall: "नई कॉल शुरू करें",
  },
  bn: {
    joinTitle: "কলে যোগ দিন",
    joinSub: "আপনি যে ভাষায় কথা বলেন সেটা বেছে নিন। সবার কথা আপনি এই ভাষাতেই পড়বেন।",
    yourName: "আপনার নাম",
    iSpeak: "আমার ভাষা",
    translateAs: "আমি",
    woman: "মহিলা",
    man: "পুরুষ",
    genderHint: "অনুবাদের ক্রিয়াপদ আর কণ্ঠস্বর এই অনুযায়ী হবে",
    readAloud: "অন্যদের কথা আমাকে পড়ে শোনান",
    spokenIn: (l: string) => `${l}-তে শোনানো হবে`,
    joinBtn: "কলে যোগ দিন",
    orbHint: "কিছু বলুন। আলো আপনার কণ্ঠের সঙ্গে নড়বে",
    micInsecure: "এই ঠিকানায় ব্রাউজার মাইক খুলতে পারছে না। Setu https-এ খুলুন।",
    micDenied: "Setu-র আপনার মাইক লাগবে। ব্রাউজারে অনুমতি দিন, তারপর পেজটা আবার খুলুন।",
    mock: "ডেমো মোড: এগুলো আগে থেকে ঠিক করা বাক্য, কারও আসল কথা নয়",
    voice: "কণ্ঠ",
    readingIn: (l: string) => `${l}-তে পড়ছেন`,
    emptyFeed: (l: string) => `কেউ কথা বললে তাঁর কথা এখানে ${l}-তে দেখাবে`,
    leftCall: "কল ছেড়ে গেছেন",
    muted: "মিউট",
    speaking: "কথা বলছেন",
    waitingFamily: "পরিবারের অপেক্ষায়",
    translating: "অনুবাদ হচ্ছে",
    readingAloud: "শোনানো হচ্ছে",
    listening: "শুনছেন",
    youMuted: "আপনার মাইক বন্ধ",
    youSpeaking: "আপনি কথা বলছেন",
    you: "আপনি",
    relayTranslating: (n: string) => `${n}-এর জন্য অনুবাদ হচ্ছে`,
    relayHearing: (n: string) => `${n} আপনার কথা শুনছেন`,
    relayBoth: (n: string) => `${n} আপনার কথা শুনছেন, বাকিটা অনুবাদ হচ্ছে`,
    inviteSub: "ওঁদের এই লিংকটা পাঠান। যোগ দেওয়ার সময় ওঁরা নিজের ভাষা বেছে নেবেন।",
    copyLink: "লিংক কপি করুন",
    copied: "কপি হয়েছে",
    mute: "মিউট",
    unmute: "মাইক চালু করুন",
    voiceOn: "কণ্ঠ চালু",
    voiceOff: "কণ্ঠ বন্ধ",
    language: "ভাষা",
    testClip: "টেস্ট ক্লিপ",
    stopClip: "ক্লিপ থামান",
    clipsHint: "এটা কলে এমনভাবে চলবে যেন আপনি বলছেন। অন্য ভাষার ক্লিপ বাছলে আপনার ভাষাও বদলে যাবে।",
    leave: "কল ছাড়ুন",
    photo: "ছবি পাঠান",
    photoReading: "ছবিটা পড়া হচ্ছে",
    photoTag: "ছবি",
    ended: "কল শেষ",
    endedSub: "সবাই বেরিয়ে গেলে কথাবার্তা আগের কলে রাখা থাকে।",
    seeCall: "এই কলটা দেখুন",
    home: "হোম",
    newCall: "নতুন কল শুরু করুন",
  },
} satisfies Record<"en" | "hi" | "bn", Record<string, string | ((s: string) => string)>>;

export type Strings = (typeof T)["en"];

/** Interface text in Hindi, Bengali or English. Other languages read the English interface for
 *  now; their calls, captions and voice are fully in their own language. */
function uiLang(ui: Lang): "en" | "hi" | "bn" {
  return ui === "hi" || ui === "bn" ? ui : "en";
}

export function t(ui: Lang): Strings {
  return T[uiLang(ui)];
}

/** A language's name, written in the interface language. */
export function langName(ui: Lang, l: Lang): string {
  return NAMES[uiLang(ui)][l];
}

/** The language this browser last joined a call in, for screens shown before joining. */
export function savedLang(): Lang {
  if (typeof window === "undefined") return "en";
  try {
    const l = JSON.parse(localStorage.getItem("setu:me") ?? "{}").lang;
    return l in LANGS ? (l as Lang) : "en";
  } catch {
    return "en";
  }
}
