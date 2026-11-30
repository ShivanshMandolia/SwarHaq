/** External input adapters may propose a turn, but the composer owns submission. */
export interface VoiceInputProvider {
  fromInsertion(text: string, current: string, trusted: boolean, autoSend?: boolean): string | null;
  fromPasteEdit(value: string, current: string, event: Pick<InputEvent, "inputType" | "isTrusted" | "isComposing">, autoSend?: boolean): string | null;
}

export const autoSendDelay = 1200;
const standalone = /^(?:bhejo|भेजो)[.!?।\s]*$/iu;
const terminal = /[\s,.!?।]+(?:bhejo|भेजो)[.!?।\s]*$/iu;

export function stripSpokenSend(text: string) {
  return text.trim().replace(terminal, "").trim();
}

export function isPromptEcho(transcript: string, prompt: string) {
  const words = (text: string) => text.normalize("NFC").toLowerCase().replace(/[^\p{L}\p{M}\p{N}]+/gu, " ").trim();
  const heard = words(transcript).replace(/(?:^| )(?:your turn now|अब आपकी बारी है)$/, "").trim();
  return heard.split(" ").length >= 4 && ` ${words(prompt)} `.includes(` ${heard} `);
}

function fromInsertion(text: string, current: string, trusted: boolean, autoSend = false) {
  if (!trusted || !text.trim() || /[\r\n]/.test(text)) return null;
  const value = text.trim();
  if (standalone.test(value))
    return current.trim() && !/[\r\n]/.test(current) ? stripSpokenSend(current) : null;
  // A complete, trusted paste into an empty field. Bhejo remains a manual-mode option.
  if (current.trim() || (!autoSend && !terminal.test(value))) return null;
  return stripSpokenSend(value) || null;
}

export const wisprFlowDesktop: VoiceInputProvider = {
  fromInsertion,
  fromPasteEdit(value, current, event, autoSend) {
    // Some browsers expose the committed paste through the input event only.
    if (event.inputType !== "insertFromPaste" || event.isComposing || !value.startsWith(current)) return null;
    return fromInsertion(value.slice(current.length), current, event.isTrusted, autoSend);
  },
};
