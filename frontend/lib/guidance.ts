export type Language = "en" | "hi";
export type LocalizedText = Record<Language, string>;

export type Guidance = {
  // This text may play automatically after the listener turns voice on.
  text: LocalizedText;
  // These details require an explicit action each time they are spoken.
  details?: LocalizedText | null;
};

export const connectionIssue: Guidance = {
  text: {
    en: "The request could not be verified. Check the current record or try again.",
    hi: "अनुरोध की पुष्टि नहीं हुई। मौजूदा रिकॉर्ड जाँचें या फिर से कोशिश करें।",
  },
};
