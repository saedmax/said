// Sends the rendered pen path to Claude and returns its guess.
// Raw fetch because this is a static, build-free page (no bundler for the SDK).

const API_URL = "https://api.anthropic.com/v1/messages";
const MODEL = "claude-opus-5-5";

const PROMPT = `This image is a motion trace of a pen, captured by tracking the pen
from a camera while someone wrote by hand. It is a noisy projection of the
real writing: letters are joined, slanted, and wobbly, and pen lifts may
show as extra connecting lines. Read it as handwriting.
Reply with JSON only: {"guess": "<most likely text>", "alternatives": ["<up to 3 others>"], "confidence": <0-1>}`;

/** Pull the first JSON object out of model text. */
export function parseGuess(text) {
  const match = text.match(/\{[\s\S]*\}/);
  if (!match) return { guess: text.trim(), alternatives: [], confidence: null };
  try {
    const data = JSON.parse(match[0]);
    return {
      guess: String(data.guess ?? "").trim(),
      alternatives: Array.isArray(data.alternatives) ? data.alternatives.map(String) : [],
      confidence: typeof data.confidence === "number" ? data.confidence : null,
    };
  } catch {
    return { guess: text.trim(), alternatives: [], confidence: null };
  }
}

/** Resolve Claude's in-page `sample` capability when hosted as a claude.ai artifact; else null. */
export async function getSampler() {
  try {
    const sample = await window.claude?.use?.("sample");
    if (!sample) return null;
    const limits = await sample.limits?.();
    return limits && limits.images === false ? null : sample;
  } catch {
    return null;
  }
}

/** Ask Claude through the artifact `sample` capability (no API key needed). */
export async function guessWithSampler(sample, pngBlob) {
  try {
    const { text } = await sample(PROMPT, { images: [pngBlob], modelTier: "complex" });
    return parseGuess(text);
  } catch (err) {
    throw new Error(err?.code === "rate_limited" ? "Rate limited, try again later" : err?.message || "Request failed");
  }
}

export async function guessWriting(apiKey, pngBase64) {
  const res = await fetch(API_URL, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-api-key": apiKey,
      "anthropic-version": "2023-06-01",
      "anthropic-beta": "server-side-fallback-2026-07-01",
      "anthropic-dangerous-direct-browser-access": "true",
    },
    body: JSON.stringify({
      model: MODEL,
      max_tokens: 4000,
      output_config: { effort: "medium" },
      fallbacks: "default",
      messages: [
        {
          role: "user",
          content: [
            { type: "image", source: { type: "base64", media_type: "image/png", data: pngBase64 } },
            { type: "text", text: PROMPT },
          ],
        },
      ],
    }),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = body?.error?.message || `HTTP ${res.status}`;
    throw new Error(res.status === 401 ? "Invalid API key" : msg);
  }
  if (body.stop_reason === "refusal") throw new Error("Model declined this request");
  const text = (body.content || []).filter((b) => b.type === "text").map((b) => b.text).join("");
  return parseGuess(text);
}
