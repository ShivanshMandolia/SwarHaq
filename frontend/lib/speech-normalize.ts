import type { Language } from "./guidance";

const hindi = [
  "शून्य एक दो तीन चार पाँच छह सात आठ नौ",
  "दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस",
  "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस",
  "तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस",
  "चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास",
  "पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ",
  "साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर",
  "सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी",
  "अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सतासी अट्ठासी नवासी",
  "नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे",
].join(" ").split(" ");
const english = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" ");
const tens = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split(" ");
const scales = [
  [10_000_000, "crore", "करोड़"],
  [100_000, "lakh", "लाख"],
  [1_000, "thousand", "हज़ार"],
  [100, "hundred", "सौ"],
] as const;
const hindiMonths = "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(" ");
const englishMonths = "January February March April May June July August September October November December".split(" ");
const names: Record<string, string> = { aslam: "असलम", blouse: "ब्लाउज़", blouses: "ब्लाउज़", kurta: "कुर्ता", dupatta: "दुपट्टा" };

export function numberWords(number: number, language: Language): string {
  if (!Number.isSafeInteger(number)) return String(number);
  if (number < 0) return `${language === "hi" ? "ऋण" : "minus"} ${numberWords(-number, language)}`;
  const scale = scales.find(([unit]) => number >= unit);
  if (scale) {
    const [unit, en, hi] = scale;
    const rest = number % unit;
    return `${numberWords(Math.floor(number / unit), language)} ${language === "hi" ? hi : en}${rest ? ` ${numberWords(rest, language)}` : ""}`;
  }
  if (language === "hi") return hindi[number];
  if (number < 20) return english[number];
  const rest = number % 10;
  return tens[Math.floor(number / 10)] + (rest ? `-${english[rest]}` : "");
}

function currency(value: string, language: Language) {
  const [whole, decimal] = value.replaceAll(",", "").split(".");
  const rupees = numberWords(Number(whole), language);
  const paise = Number((decimal ?? "").padEnd(2, "0"));
  if (language === "hi") return `${rupees} ${Number(whole) === 1 ? "रुपया" : "रुपये"}${paise ? ` ${numberWords(paise, language)} ${paise === 1 ? "पैसा" : "पैसे"}` : ""}`;
  return `${rupees} ${Number(whole) === 1 ? "rupee" : "rupees"}${paise ? ` and ${numberWords(paise, language)} ${paise === 1 ? "paisa" : "paise"}` : ""}`;
}

export function normalizeForSpeech(text: string, language: Language): string {
  // Transform value tokens and leave batch IDs and alphanumeric references intact.
  const result = text.replace(/[०-९]/g, (digit) => String("०१२३४५६७८९".indexOf(digit)))
    .replace(/\b(\d{4})-(\d{2})-(\d{2})\b/g, (original, y: string, m: string, d: string) => {
      const month = (language === "hi" ? hindiMonths : englishMonths)[Number(m) - 1];
      return month && Number(d) >= 1 && Number(d) <= 31
        ? `${numberWords(Number(d), language)} ${month} ${numberWords(Number(y), language)}` : original;
    })
    .replace(/₹\s*(\d+(?:,\d+)*(?:\.\d{1,2})?)(?!\d|[.,]\d)/g, (_, value: string) => currency(value, language))
    .replace(/(?<![\p{L}\p{N}_-])(\d+(?:,\d+)*)(?![\p{L}\p{N}_-]|\.\d)/gu, (value) => (
      /^0\d+$/.test(value) ? [...value].map((digit) => numberWords(Number(digit), language)).join(" ") :
        numberWords(Number(value.replaceAll(",", "")), language)
    ));
  return language === "hi" ? result.replace(/\b(?:aslam|blouses?|kurta|dupatta)\b/gi, (word) => names[word.toLowerCase()]) : result;
}
