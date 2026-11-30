/** External input adapters may propose a turn, but the composer owns submission. */
export interface VoiceInputProvider {
  fromInsertion(text: string, current: string, trusted: boolean): string | null;
  fromPasteEdit(value: string, current: string, event: Pick<InputEvent, "inputType" | "isTrusted" | "isComposing">): string | null;
}

const standalone = /^(?:bhejo|भेजो)[.!?।\s]*$/iu;
const terminal = /[\s,.!?।]+(?:bhejo|भेजो)[.!?।\s]*$/iu;

export function stripSpokenSend(text: string) {
  return text.trim().replace(terminal, "").trim();
}

function fromInsertion(text: string, current: string, trusted: boolean) {
  if (!trusted || !text.trim() || /[\r\n]/.test(text)) return null;
  const value = text.trim();
  if (standalone.test(value))
    return current.trim() && !/[\r\n]/.test(current) ? stripSpokenSend(current) : null;
  // One complete insertion into an empty field, or a separate spoken marker.
  if (current.trim() || !terminal.test(value)) return null;
  return stripSpokenSend(value) || null;
}

export const wisprFlowDesktop: VoiceInputProvider = {
  fromInsertion,
  fromPasteEdit(value, current, event) {
    // Some browsers expose the committed paste through the input event only.
    if (event.inputType !== "insertFromPaste" || event.isComposing || !value.startsWith(current)) return null;
    return fromInsertion(value.slice(current.length), current, event.isTrusted);
  },
};
