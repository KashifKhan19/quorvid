// Pasting a bulleted list ("- topic", "* topic", "• topic", "1. topic", "1) topic") is the
// natural way most people bring in a list of ideas (from notes, ChatGPT, a doc outline,
// etc.) -- without stripping the marker, it would get treated as part of the actual
// prompt/topic and end up read aloud in narration, or baked into an image generation prompt.
export function stripBulletPrefix(line) {
  return line.trim().replace(/^(?:[-*•]|\d+[.)])\s+/, "").trim();
}

export function parsePromptList(raw) {
  return raw
    .split("\n")
    .map(stripBulletPrefix)
    .filter(Boolean);
}
