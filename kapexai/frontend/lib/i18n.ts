// The website's own words, in English and Hindi. The plan's text comes from the backend, written
// in the language the user chose; product and country names come from UN Comtrade, in English.

import type { Experience, Path, Stage, StepKind, Verdict } from "./types";

export type Lang = "en" | "hi";

export const LANGS: Lang[] = ["en", "hi"];

/** Locales for numbers and dates. Hindi uses the Indian system: "2.7 करोड़", "2,70,06,969". */
export const NUMBER_LOCALE: Record<Lang, string> = { en: "en-US", hi: "hi-IN" };
export const DATE_LOCALE: Record<Lang, string> = { en: "en-GB", hi: "hi-IN" };

const en = {
  langName: "English",
  language: "Language",

  // top bar and footer
  brandSub: "Small business advisory",
  howItWorks: "How it works",
  sampleReport: "Sample report",
  footBrand: "Small business advisory, India",
  footNote: "Trade figures: UN Comtrade. Guidance only, not legal, tax or financial advice.",

  // landing
  eyebrow: "For businesses in India",
  heroTitle: "Turn your business idea into a clear plan",
  lede:
    "Papad made at home for your neighbourhood, candles sold online across India, or mangoes shipped abroad: " +
    "tell us your idea. You get an honest assessment and a step-by-step plan, with the registrations you need " +
    "and the first thing to do.",
  assurances: [
    "Plans for selling in your city, across India, or abroad",
    "Export and import figures from UN Comtrade, each footnoted to its source",
    "What we could not verify is listed, never guessed",
  ],
  briefTitle: "Request your report",
  briefNote: "Takes about a minute. No account needed.",
  queryLabel: "What business do you want to start or grow?",
  queryPlaceholder: "e.g. I want to start a papad business from home in Indore",
  queryHelp:
    "Say what you make or sell, and where: your city, across India, or abroad. We’ll ask about anything missing.",
  submit: "Get my report",
  examples: "Examples",
  exampleQueries: [
    "Start a papad business from home in my city",
    "Sell handmade candles across India online",
    "Export Alphonso mangoes from India to Dubai",
    "Import cashew nuts from Vietnam",
  ],
  reading: "Reviewing your request…",
  planning: "Preparing your report…",
  planningNote: "This can take a minute.",
  cancel: "Cancel",
  seconds: (s: number) => `${s}s`,
  tooShort: "Please describe your idea in a few more words.",
  declined: "KapexAI can't help with this request.",
  failed: "Something went wrong. Please try again.",
  cannotShow: (message: string) =>
    `We got your plan but could not show it (${message}). If you just updated KapexAI, restart the backend ` +
    "window, then make the plan again.",
  howSteps: [
    [
      "Describe your idea",
      "A sentence or two: what you make or sell, and where you want to sell it. If something is unclear, we ask.",
    ],
    [
      "We plan your path",
      "In your city or across India: registrations, pricing and first customers. For export or import, we also " +
        "check the official trade figures in UN Comtrade.",
    ],
    [
      "You get an advisory report",
      "Our assessment, the key numbers, a step-by-step plan and the main risks. Save it as a PDF to share.",
    ],
  ],
  contentsTitle: "What your report includes",
  contentsNote: "The same structure every time, so you can compare ideas side by side.",
  contents: [
    ["Our assessment", "A clear verdict on the idea, with the reasons and the biggest risks"],
    ["The market in numbers", "For export and import: trade value, growth and your market’s share, charted"],
    ["Your action plan", "Steps in order, each with a first action and a finish line"],
    ["Strategic analysis", "Frameworks such as SWOT, applied to your idea"],
    ["What we could not verify", "The gaps to check yourself before you commit money"],
    ["Sources", "Every figure with its source, period and retrieval date"],
  ],
  seeSample: "See a sample report",

  // questions
  continue: "Continue",
  choose: "Choose…",
  skipProduct: "Skip this and plan without trade figures (for example, if you sell a service)",
  pathLabel: "Path",
  whatYouSell: "What you sell",
  sellingTo: "Selling to",
  buyingFrom: "Buying from",
  paths: {
    local: "In your city or town",
    national: "Across India",
    export: "Export (selling abroad)",
    import: "Import (buying from abroad)",
  } satisfies Record<Path, string>,
  pathShort: {
    local: "In my city",
    national: "Across India",
    export: "Export",
    import: "Import",
  } satisfies Record<Path, string>,

  // changing a plan
  change: "Change",
  whatFor: "What this plan is for",
  whereYouSell: "Where you sell",
  keep: (what: string) => `Keep: ${what}`,
  describeProduct: "Describe your product",
  cityLabel: "Your city or town",
  cityPlaceholder: "For example, Indore",
  loadingCountries: "Loading the country list…",
  countriesFailed: "Could not load the country lists.",
  notSureMarket: "Not sure yet: show me the biggest markets",
  update: "Update the report",
  otherLanguage: "This report is in Hindi.",
  remake: "Make it again in English",

  // the report
  sampleBanner: "Sample plan with made-up numbers, to preview the layout. Not real trade data.",
  eyebrowSample: "Sample advisory report",
  eyebrowReport: "Advisory report",
  savePdf: "Save as PDF",
  preparedFor: "Prepared for",
  date: "Date",
  basedOn: "Based on",
  figures: (n: number) => `${n} sourced ${n === 1 ? "figure" : "figures"}`,
  noTradeFigures: "No trade figures",
  adviserGuidance: "Adviser guidance, no market figures",
  nav: {
    overview: "Overview",
    assessment: "Assessment",
    market: "Market",
    steps: "Steps",
    analysis: "Analysis",
    ask: "Questions",
    sources: "Sources",
  },
  planSections: "Plan sections",
  progress: (done: number, total: number) => `${done} of ${total} steps done`,
  analysisTitle: "Strategic analysis",
  gapsTitle: "What we could not verify",
  gapsNote: "We found no reliable data for these. Check them yourself before you commit money.",
  sourcesTitle: "Sources",
  retrieved: "retrieved",

  // assessment
  assessmentTitle: "Our assessment",
  verdicts: {
    promising: "Promising",
    promising_if: "Promising, with conditions",
    hard: "Hard",
    unclear: "Not enough data to judge",
  } satisfies Record<Verdict, string>,
  why: "Why",
  risks: "Biggest risks",
  basis: "Based on experience with businesses like yours, not on market figures.",

  // steps
  planTitle: "Your action plan",
  openAll: "Open all",
  closeAll: "Close all",
  startOver: "Start over",
  nextUp: "Next up",
  allDone: "All done",
  allDoneNote: "Time to make your first sale.",
  stage: (n: number) => `Stage ${n}`,
  sideBySide: " · these can run side by side",
  kinds: {
    research: "Research",
    production: "Production",
    legal: "Legal",
    logistics: "Logistics",
    finance: "Finance",
    sales: "Sales",
  } satisfies Record<StepKind, string>,
  startHere: "Start here",
  after: (titles: string) => `after ${titles}`,
  markDone: "Mark as done",
  markNotDone: "Mark as not done",
  doneAria: (title: string) => `Done: ${title}`,
  doFirst: "Do this first",
  doneWhen: "You’re done when",
  youNeed: "You’ll need",

  // market
  marketTitle: "The market in numbers",
  country: (name: string) => name,
  total: (reporter: string, exports: boolean, period: string) =>
    `${reporter}’s ${exports ? "exports to" : "imports from"} all countries, ${period}`,
  changeNote: (pct: string, up: boolean, period: string) => `${pct} ${up ? "up" : "down"} from ${period}`,
  share: (exports: boolean, partner: string) => `Share ${exports ? "sold to" : "bought from"} ${partner}`,
  shareOf: "of the total, from",
  and: "and",
  weight: (period: string) => `Weight shipped, ${period}`,
  caption: (reporter: string, exports: boolean, product: string, period: string) =>
    `${reporter}’s ${exports ? "exports" : "imports"} of HS ${product} by ${exports ? "buyer" : "supplier"} ` +
    `country, ${period}`,
  countryCol: "Country",
  valueCol: "Value",
  sourceCol: "Source",
  yourMarket: "your market",
  showTable: "Show as table",
  showChart: "Show as chart",
  sourceN: (n: number | undefined) => `source ${n}`,

  // follow-up questions
  askTitle: "Questions about this report",
  askNoteFacts:
    "Ask anything about the plan. Answers follow the same rule as the report: every number comes from a source " +
    "listed below.",
  askNoteNoFacts:
    "Ask anything about the plan. Answers never make up figures: where a number would matter, we tell you how " +
    "to find it.",
  thinking: "Thinking…",
  stop: "Stop",
  yourQuestion: "Your question",
  ask: "Ask",
  suggested: {
    week: "What should I do this week?",
    documents: "Which documents do I need, and in what order?",
    compare: (partner: string) => `How does ${partner} compare with the other markets?`,
    wrong: "What could go wrong, and how do I avoid it?",
  },
  askExample: {
    local: "e.g. Can I sell from home without a shop?",
    national: "e.g. Do I need GST to sell on Amazon?",
    export: "e.g. Do I need a cold store at the port?",
    import: "e.g. Do I need a cold store at the port?",
  } satisfies Record<Path, string>,

  // figures in text
  dataUnavailable: "[data unavailable]",
  factAria: (value: string, n: number | undefined, label: string) => `${value}, source ${n}: ${label}`,

  // errors from the API client
  unreachable: (base: string) => `Could not reach the KapexAI server at ${base}. Is the backend running?`,
  serverError: (status: number) => `Something went wrong on the server (error ${status}). Please try again.`,

  // the conversation: one stage at a time, the numbers last
  stagesLabel: "Where you are",
  stageNames: ["Your idea", "About you", "Our take", "Your steps", "The numbers"],
  stageEnd: "What’s next",
  sayAsk: "Got it. A few quick questions so the plan fits you.",
  sayAskMore: "Next question.",
  sayReading: "One moment…",
  sayPlanning: "Thanks. I’m working out your plan now.",
  sayTake: "Here’s my honest take.",
  sayFirstStep: "Let’s go one step at a time. Here’s the first.",
  sayNextStep: "Next step.",
  sayLastStep: "Last step.",
  sayNumbers: "Now the numbers. Just the ones that matter.",
  sayNoFigures:
    "That’s your plan. There are no official figures for a business like yours, so it rests on experience, " +
    "not market data.",
  sayFiguresMissing: "That’s your plan. We could not get trade figures for it this time, so there are no numbers to show.",
  soFar: "So far:",
  profile: {
    experience: {
      local: "Have you run a business like this before?",
      national: "Have you run a business like this before?",
      export: "Have you exported anything before?",
      import: "Have you imported anything before?",
    } satisfies Record<Path, string>,
    experienceOptions: { new: "No, this is my first time", experienced: "Yes, I have" } satisfies Record<Experience, string>,
    stage: "Where are you today?",
    stageOptions: { idea: "It’s just an idea so far", selling: "I already make or sell this" } satisfies Record<Stage, string>,
  },
  takeBadges: {
    promising: "Yes, this can work",
    promising_if: "It can work, if…",
    hard: "This will be hard",
    unclear: "Hard to say yet",
  } satisfies Record<Verdict, string>,
  whatFirst: "What do I do first?",
  whyThink: "Why do you think so?",
  hideWhy: "Hide the reasons",
  numbersLater: "You’ll see the numbers at the end.",
  stepOf: (n: string, total: string) => `Step ${n} of ${total}`,
  nextStep: "Got it, next step",
  showNumbers: "Show me the numbers",
  finish: "Finish",
  back: "Back",
  allSteps: "See all the steps at once",
  fullReport: "See the full report",
  fullReportNote: "Every figure with its source, all the steps, and Save as PDF.",
  backToTalk: "Back to the conversation",
  startAgain: "Start again",
  tryAgain: "Try again",
  num: {
    yourMarket: (partner: string, exports: boolean) => (exports ? `Your market: ${partner}` : `Your supplier: ${partner}`),
    biggest: (partner: string, exports: boolean) =>
      exports ? `The biggest buyer: ${partner}` : `The biggest supplier: ${partner}`,
    marketPlain: (partner: string, exports: boolean, period: string) =>
      exports ? `What ${partner} paid for this product from India in ${period}.` : `What India paid ${partner} for this product in ${period}.`,
    share: (portion: string, exports: boolean) =>
      exports ? `That is ${portion} of what India earns selling it abroad.` : `That is ${portion} of what India spends buying it abroad.`,
    oneIn: (n: string) => `about 1 in every ${n} dollars`,
    overHalf: "more than half",
    growing: "The market is growing",
    shrinking: "The market is shrinking",
    steady: "The market is steady",
    trendPlain: (from: string, exports: boolean, to: string) =>
      `India’s ${exports ? "exports" : "imports"} of this product, all countries, ${from} to ${to}.`,
    whole: "The whole market",
    wholePlain: (period: string, exports: boolean) =>
      `India’s ${exports ? "exports" : "imports"} of this product, all countries, in ${period}.`,
    others: (exports: boolean): string => (exports ? "Other big buyers" : "Other big suppliers"),
    othersPlain: (list: string, exports: boolean) =>
      exports
        ? `${list} buy a lot of it too. If one market is slow, you can sell in another.`
        : `${list} sell a lot of it too. If one supplier lets you down, you can buy from another.`,
    source: (source: string, product: string) => `Source: ${source}, HS ${product}, which can be broader than your product.`,
  },
};

export type Strings = typeof en;

const hi: Strings = {
  langName: "हिंदी",
  language: "भाषा",

  brandSub: "छोटे कारोबार के लिए सलाह",
  howItWorks: "यह कैसे काम करता है",
  sampleReport: "नमूना रिपोर्ट",
  footBrand: "छोटे कारोबार के लिए सलाह, भारत",
  footNote: "व्यापार के आँकड़े: UN Comtrade। सिर्फ़ मार्गदर्शन, कानूनी, टैक्स या वित्तीय सलाह नहीं।",

  eyebrow: "भारत के कारोबारियों के लिए",
  heroTitle: "अपने कारोबार के आइडिया को साफ़ योजना में बदलें",
  lede:
    "मोहल्ले के लिए घर में बने पापड़, पूरे भारत में ऑनलाइन बिकती मोमबत्तियाँ, या विदेश भेजे जाने वाले आम: " +
    "हमें अपना आइडिया बताइए। आपको मिलेगा एक ईमानदार आकलन और कदम-दर-कदम योजना, ज़रूरी रजिस्ट्रेशन और " +
    "सबसे पहला काम।",
  assurances: [
    "अपने शहर में, पूरे भारत में या विदेश में बेचने की योजना",
    "निर्यात और आयात के आँकड़े UN Comtrade से, हर आँकड़े के साथ उसका स्रोत",
    "जिसकी पुष्टि नहीं हो पाई, वह साफ़ लिखा जाता है, अंदाज़ा नहीं लगाया जाता",
  ],
  briefTitle: "अपनी रिपोर्ट पाएँ",
  briefNote: "लगभग एक मिनट लगता है। कोई अकाउंट नहीं चाहिए।",
  queryLabel: "आप कौन-सा कारोबार शुरू करना या बढ़ाना चाहते हैं?",
  queryPlaceholder: "जैसे: इंदौर में घर से पापड़ का कारोबार शुरू करना है",
  queryHelp:
    "बताइए कि आप क्या बनाते या बेचते हैं, और कहाँ बेचना है: अपने शहर में, पूरे भारत में, या विदेश में। " +
    "जो बात छूट जाएगी, वह हम पूछ लेंगे।",
  submit: "मेरी रिपोर्ट बनाइए",
  examples: "उदाहरण",
  exampleQueries: [
    "अपने शहर में घर से पापड़ का कारोबार शुरू करना है",
    "पूरे भारत में ऑनलाइन हाथ से बनी मोमबत्तियाँ बेचनी हैं",
    "भारत से दुबई को अल्फांसो आम का निर्यात करना है",
    "वियतनाम से काजू का आयात करना है",
  ],
  reading: "आपका अनुरोध देख रहे हैं…",
  planning: "आपकी रिपोर्ट तैयार हो रही है…",
  planningNote: "इसमें एक मिनट लग सकता है।",
  cancel: "रद्द करें",
  seconds: (s: number) => `${s} सेकंड`,
  tooShort: "कृपया अपना आइडिया थोड़ा और बताइए।",
  declined: "इस अनुरोध में KapexAI मदद नहीं कर सकता।",
  failed: "कुछ गड़बड़ हो गई। कृपया फिर कोशिश करें।",
  cannotShow: (message: string) =>
    `आपकी योजना मिल गई, पर हम उसे दिखा नहीं पाए (${message})। अगर आपने अभी KapexAI अपडेट किया है, तो ` +
    "बैकएंड वाली विंडो दोबारा चालू करें और फिर से योजना बनाएँ।",
  howSteps: [
    [
      "अपना आइडिया बताइए",
      "एक-दो वाक्य: आप क्या बनाते या बेचते हैं, और कहाँ बेचना है। कुछ साफ़ न हो, तो हम पूछ लेंगे।",
    ],
    [
      "हम आपका रास्ता तय करते हैं",
      "अपने शहर या पूरे भारत के लिए: रजिस्ट्रेशन, दाम और पहले ग्राहक। निर्यात या आयात के लिए हम UN Comtrade " +
        "के आधिकारिक आँकड़े भी देखते हैं।",
    ],
    [
      "आपको सलाह की रिपोर्ट मिलती है",
      "हमारा आकलन, ज़रूरी आँकड़े, कदम-दर-कदम योजना और बड़े जोखिम। दूसरों को दिखाने के लिए PDF सेव करें।",
    ],
  ],
  contentsTitle: "आपकी रिपोर्ट में क्या होगा",
  contentsNote: "हर बार एक जैसा ढाँचा, ताकि आप अलग-अलग आइडिया की तुलना कर सकें।",
  contents: [
    ["हमारा आकलन", "आइडिया पर साफ़ राय, उसकी वजहें और सबसे बड़े जोखिम"],
    ["बाज़ार आँकड़ों में", "निर्यात और आयात के लिए: व्यापार का मूल्य, बढ़त-घटत और आपके बाज़ार का हिस्सा, चार्ट में"],
    ["आपकी कार्य योजना", "क्रम से कदम, हर कदम का पहला काम और कब पूरा मानें"],
    ["रणनीतिक विश्लेषण", "SWOT जैसे ढाँचे, आपके आइडिया पर लागू"],
    ["जिसकी पुष्टि नहीं हो पाई", "पैसा लगाने से पहले खुद जाँचने वाली बातें"],
    ["स्रोत", "हर आँकड़ा, उसके स्रोत, अवधि और तारीख के साथ"],
  ],
  seeSample: "नमूना रिपोर्ट देखें",

  continue: "आगे बढ़ें",
  choose: "चुनें…",
  skipProduct: "इसे छोड़ें और व्यापार के आँकड़ों के बिना योजना बनाएँ (जैसे, अगर आप कोई सेवा देते हैं)",
  pathLabel: "रास्ता",
  whatYouSell: "आप क्या बेचते हैं",
  sellingTo: "किस देश को बेचना है",
  buyingFrom: "किस देश से खरीदना है",
  paths: {
    local: "अपने शहर या कस्बे में",
    national: "पूरे भारत में",
    export: "निर्यात (विदेश में बेचना)",
    import: "आयात (विदेश से खरीदना)",
  },
  pathShort: {
    local: "मेरे शहर में",
    national: "पूरे भारत में",
    export: "निर्यात",
    import: "आयात",
  },

  change: "बदलें",
  whatFor: "यह योजना किसके लिए है",
  whereYouSell: "कहाँ बेचना है",
  keep: (what: string) => `यही रहे: ${what}`,
  describeProduct: "अपना उत्पाद बताइए",
  cityLabel: "आपका शहर या कस्बा",
  cityPlaceholder: "जैसे, इंदौर",
  loadingCountries: "देशों की सूची आ रही है…",
  countriesFailed: "देशों की सूची नहीं आ पाई।",
  notSureMarket: "अभी पता नहीं: सबसे बड़े बाज़ार दिखाइए",
  update: "रिपोर्ट अपडेट करें",
  otherLanguage: "यह रिपोर्ट अंग्रेज़ी में है।",
  remake: "हिंदी में फिर से बनाइए",

  sampleBanner: "लेआउट दिखाने के लिए बनावटी आँकड़ों वाली नमूना योजना। यह असली व्यापार डेटा नहीं है।",
  eyebrowSample: "नमूना सलाह रिपोर्ट",
  eyebrowReport: "सलाह रिपोर्ट",
  savePdf: "PDF सेव करें",
  preparedFor: "किसके लिए",
  date: "तारीख",
  basedOn: "आधार",
  figures: (n: number) => `स्रोत वाले ${n} आँकड़े`,
  noTradeFigures: "व्यापार के आँकड़े नहीं",
  adviserGuidance: "सलाहकार का अनुभव, बाज़ार के आँकड़े नहीं",
  nav: {
    overview: "सार",
    assessment: "आकलन",
    market: "बाज़ार",
    steps: "कदम",
    analysis: "विश्लेषण",
    ask: "सवाल",
    sources: "स्रोत",
  },
  planSections: "योजना के हिस्से",
  progress: (done: number, total: number) => `${total} में से ${done} कदम पूरे`,
  analysisTitle: "रणनीतिक विश्लेषण",
  gapsTitle: "जिसकी पुष्टि नहीं हो पाई",
  gapsNote: "इनके लिए हमें भरोसेमंद डेटा नहीं मिला। पैसा लगाने से पहले खुद जाँच लें।",
  sourcesTitle: "स्रोत",
  retrieved: "लिया गया",

  assessmentTitle: "हमारा आकलन",
  verdicts: {
    promising: "अच्छी संभावना",
    promising_if: "शर्तों के साथ अच्छी संभावना",
    hard: "मुश्किल",
    unclear: "राय देने के लिए डेटा काफ़ी नहीं",
  },
  why: "क्यों",
  risks: "सबसे बड़े जोखिम",
  basis: "यह राय आप जैसे कारोबारों के अनुभव पर है, बाज़ार के आँकड़ों पर नहीं।",

  planTitle: "आपकी कार्य योजना",
  openAll: "सब खोलें",
  closeAll: "सब बंद करें",
  startOver: "फिर से शुरू करें",
  nextUp: "अगला कदम",
  allDone: "सब पूरा",
  allDoneNote: "अब पहली बिक्री की बारी।",
  stage: (n: number) => `चरण ${n}`,
  sideBySide: " · ये साथ-साथ हो सकते हैं",
  kinds: {
    research: "जानकारी",
    production: "उत्पादन",
    legal: "कानूनी",
    logistics: "माल भेजना",
    finance: "पैसा",
    sales: "बिक्री",
  },
  startHere: "यहाँ से शुरू करें",
  after: (titles: string) => `${titles} के बाद`,
  markDone: "पूरा हुआ",
  markNotDone: "अभी पूरा नहीं",
  doneAria: (title: string) => `पूरा: ${title}`,
  doFirst: "पहले यह करें",
  doneWhen: "पूरा तब मानें जब",
  youNeed: "आपको चाहिए",

  marketTitle: "बाज़ार आँकड़ों में",
  country: (name: string) => (name === "India" ? "भारत" : name),
  total: (reporter: string, exports: boolean, period: string) =>
    exports ? `सभी देशों को ${reporter} का निर्यात, ${period}` : `सभी देशों से ${reporter} का आयात, ${period}`,
  changeNote: (pct: string, up: boolean, period: string) => `${period} से ${pct} ${up ? "ज़्यादा" : "कम"}`,
  share: (exports: boolean, partner: string) =>
    exports ? `${partner} को बिक्री का हिस्सा` : `${partner} से खरीद का हिस्सा`,
  shareOf: "कुल का हिस्सा, स्रोत",
  and: "और",
  weight: (period: string) => `भेजे गए माल का वज़न, ${period}`,
  caption: (reporter: string, exports: boolean, product: string, period: string) =>
    exports
      ? `खरीदार देश के हिसाब से HS ${product} का ${reporter} से निर्यात, ${period}`
      : `सप्लायर देश के हिसाब से HS ${product} का ${reporter} में आयात, ${period}`,
  countryCol: "देश",
  valueCol: "मूल्य",
  sourceCol: "स्रोत",
  yourMarket: "आपका बाज़ार",
  showTable: "तालिका में दिखाएँ",
  showChart: "चार्ट में दिखाएँ",
  sourceN: (n: number | undefined) => `स्रोत ${n}`,

  askTitle: "इस रिपोर्ट के बारे में सवाल",
  askNoteFacts:
    "योजना के बारे में कुछ भी पूछें। जवाब भी रिपोर्ट वाले नियम पर चलते हैं: हर आँकड़ा नीचे दिए किसी स्रोत से आता है।",
  askNoteNoFacts:
    "योजना के बारे में कुछ भी पूछें। जवाब में कोई आँकड़ा गढ़ा नहीं जाता: जहाँ किसी संख्या की ज़रूरत हो, हम बताते हैं " +
    "कि उसे कहाँ से पता करें।",
  thinking: "सोच रहे हैं…",
  stop: "रोकें",
  yourQuestion: "आपका सवाल",
  ask: "पूछें",
  suggested: {
    week: "इस हफ़्ते मुझे क्या करना चाहिए?",
    documents: "कौन-से कागज़ चाहिए, और किस क्रम में?",
    compare: (partner: string) => `${partner} की तुलना दूसरे बाज़ारों से कैसी है?`,
    wrong: "क्या गलत हो सकता है, और उससे कैसे बचें?",
  },
  askExample: {
    local: "जैसे: क्या बिना दुकान के घर से बेच सकते हैं?",
    national: "जैसे: Amazon पर बेचने के लिए GST ज़रूरी है?",
    export: "जैसे: क्या बंदरगाह पर कोल्ड स्टोरेज चाहिए?",
    import: "जैसे: क्या बंदरगाह पर कोल्ड स्टोरेज चाहिए?",
  },

  dataUnavailable: "[डेटा उपलब्ध नहीं]",
  factAria: (value: string, n: number | undefined, label: string) => `${value}, स्रोत ${n}: ${label}`,

  unreachable: (base: string) => `${base} पर KapexAI सर्वर से संपर्क नहीं हो पाया। क्या बैकएंड चल रहा है?`,
  serverError: (status: number) => `सर्वर पर कुछ गड़बड़ हुई (एरर ${status})। कृपया फिर कोशिश करें।`,

  stagesLabel: "आप कहाँ हैं",
  stageNames: ["आपका आइडिया", "आपके बारे में", "हमारी राय", "आपके कदम", "आँकड़े"],
  stageEnd: "आगे क्या",
  sayAsk: "ठीक है। कुछ छोटे सवाल, ताकि योजना आपके हिसाब से बने।",
  sayAskMore: "अगला सवाल।",
  sayReading: "एक पल…",
  sayPlanning: "धन्यवाद। मैं अभी आपकी योजना बना रहा हूँ।",
  sayTake: "मेरी सीधी राय यह है।",
  sayFirstStep: "चलिए एक-एक कदम चलते हैं। यह रहा पहला।",
  sayNextStep: "अगला कदम।",
  sayLastStep: "आखिरी कदम।",
  sayNumbers: "अब आँकड़े। सिर्फ़ वही जो मायने रखते हैं।",
  sayNoFigures:
    "यह रही आपकी योजना। आपके जैसे कारोबार के सरकारी आँकड़े नहीं होते, इसलिए यह अनुभव पर टिकी है, " +
    "बाज़ार के आँकड़ों पर नहीं।",
  sayFiguresMissing: "यह रही आपकी योजना। इस बार हमें व्यापार के आँकड़े नहीं मिल पाए, इसलिए दिखाने को कोई आँकड़ा नहीं है।",
  soFar: "अब तक:",
  profile: {
    experience: {
      local: "क्या आपने पहले ऐसा कोई कारोबार किया है?",
      national: "क्या आपने पहले ऐसा कोई कारोबार किया है?",
      export: "क्या आपने पहले कभी निर्यात किया है?",
      import: "क्या आपने पहले कभी आयात किया है?",
    },
    experienceOptions: { new: "नहीं, यह पहली बार है", experienced: "हाँ, किया है" },
    stage: "आप अभी कहाँ हैं?",
    stageOptions: { idea: "अभी सिर्फ़ एक आइडिया है", selling: "मैं इसे पहले से बनाता या बेचता हूँ" },
  },
  takeBadges: {
    promising: "हाँ, यह चल सकता है",
    promising_if: "चल सकता है, अगर…",
    hard: "यह मुश्किल होगा",
    unclear: "अभी कहना मुश्किल है",
  },
  whatFirst: "पहले क्या करूँ?",
  whyThink: "आप ऐसा क्यों सोचते हैं?",
  hideWhy: "वजहें छिपाएँ",
  numbersLater: "आँकड़े आपको आखिर में दिखेंगे।",
  stepOf: (n: string, total: string) => `कदम ${n}, कुल ${total} में से`,
  nextStep: "समझ गया, अगला कदम",
  showNumbers: "आँकड़े दिखाइए",
  finish: "पूरा हुआ",
  back: "पीछे",
  allSteps: "सारे कदम एक साथ देखें",
  fullReport: "पूरी रिपोर्ट देखें",
  fullReportNote: "हर आँकड़ा अपने स्रोत के साथ, सारे कदम, और PDF में सेव करने का बटन।",
  backToTalk: "बातचीत पर वापस जाएँ",
  startAgain: "फिर से शुरू करें",
  tryAgain: "फिर कोशिश करें",
  num: {
    yourMarket: (partner: string, exports: boolean) => (exports ? `आपका बाज़ार: ${partner}` : `आपका सप्लायर: ${partner}`),
    biggest: (partner: string, exports: boolean) =>
      exports ? `सबसे बड़ा खरीदार: ${partner}` : `सबसे बड़ा सप्लायर: ${partner}`,
    marketPlain: (partner: string, exports: boolean, period: string) =>
      exports
        ? `${period} में ${partner} ने भारत से यह सामान खरीदने पर इतना चुकाया।`
        : `${period} में भारत ने ${partner} से यह सामान खरीदने पर इतना चुकाया।`,
    share: (portion: string, exports: boolean) =>
      exports
        ? `विदेश में इसे बेचकर भारत जितना कमाता है, यह उसका ${portion} है।`
        : `विदेश से इसे खरीदने पर भारत जितना खर्च करता है, यह उसका ${portion} है।`,
    oneIn: (n: string) => `लगभग ${n} में से 1 हिस्सा`,
    overHalf: "आधे से ज़्यादा हिस्सा",
    growing: "बाज़ार बढ़ रहा है",
    shrinking: "बाज़ार घट रहा है",
    steady: "बाज़ार स्थिर है",
    trendPlain: (from: string, exports: boolean, to: string) =>
      exports
        ? `सभी देशों को इस सामान का भारत का निर्यात, ${from} से ${to} तक।`
        : `सभी देशों से इस सामान का भारत का आयात, ${from} से ${to} तक।`,
    whole: "पूरा बाज़ार",
    wholePlain: (period: string, exports: boolean) =>
      exports ? `${period} में सभी देशों को इस सामान का भारत का निर्यात।` : `${period} में सभी देशों से इस सामान का भारत का आयात।`,
    others: (exports: boolean) => (exports ? "दूसरे बड़े खरीदार" : "दूसरे बड़े सप्लायर"),
    othersPlain: (list: string, exports: boolean) =>
      exports
        ? `${list} भी इसे खूब खरीदते हैं। एक बाज़ार धीमा हो तो आप दूसरे में बेच सकते हैं।`
        : `${list} भी इसे खूब बेचते हैं। एक सप्लायर साथ न दे तो आप दूसरे से खरीद सकते हैं।`,
    source: (source: string, product: string) => `स्रोत: ${source}, HS ${product}, जो आपके उत्पाद से बड़ी श्रेणी हो सकती है।`,
  },
};

export const STRINGS: Record<Lang, Strings> = { en, hi };

export function isLang(value: unknown): value is Lang {
  return value === "en" || value === "hi";
}
