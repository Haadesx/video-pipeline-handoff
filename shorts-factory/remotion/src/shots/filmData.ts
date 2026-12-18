// filmData — timeline, caption chunks and title card for the Film composition
// (R4, 2026-12-17). Built from the episode's own artifacts:
//   script.json  — the 9 shots + tones (hook/reveal accents)
//   clock.json   — word-level narration timing (the caption clock)
//   words.json   — the title card line (cover)
// Everything is a pure function of those files; no hand-timed numbers.
import clockJson from "../data/clock.json";
import scriptJson from "../data/script.json";
import wordsJson from "../data/words.json";

export const FPS = 30;

type ClockWord = { text: string; start: number };
type ClockSeg = { start: number; dur: number; end_of_speech: number; words: ClockWord[] };
type ScriptShot = { say: string; tone: string; show: string; facts: string[] };

const SEGS = clockJson as ClockSeg[];
const SCRIPT = scriptJson as { title: string; shots: ScriptShot[] };
const WORDS = wordsJson as { titles: string[]; description: string; tags: string[]; cover: string; cover_shot: number };

export type ShotBound = {
  index: number;
  start: number;
  end: number;
  dur: number;
  tone: string;
  say: string;
  show: string;
};

export const SHOTS: ShotBound[] = SEGS.map((seg, i) => {
  const start = Math.round(seg.start * FPS);
  const end =
    i + 1 < SEGS.length
      ? Math.round(SEGS[i + 1].start * FPS)
      : Math.round((seg.start + seg.dur) * FPS);
  const shot = SCRIPT.shots[i];
  return {
    index: i,
    start,
    end,
    dur: end - start,
    tone: shot?.tone ?? "normal",
    say: shot?.say ?? "",
    show: shot?.show ?? "",
  };
});

export const TOTAL_FRAMES = SHOTS[SHOTS.length - 1].end; // 1565 = 52.17 s — matches narration.wav exactly

export const TITLE_TEXT = WORDS.cover; // "Your Finger Leaks Electricity"
export const TITLE_FRAMES = { in: 8, land: 24, hold: 78, out: 94 };

// Caption chunks — house preset: ≤2 lines, ≤18 chars/line target (we allow 20
// so phrases stay intact: "leaking electricity." is 20), ≤4 words, closed at
// sentence punctuation. Each word carries its own spoken frame and rises on
// it (SyncCaption.tsx). Accent words only in hook/reveal shots, on the story's
// keyword load: electricity / charge / grid / gloves.
const MAX_CHARS = 20;
const MAX_WORDS = 4;
const ACCENT_KEYWORDS = new Set(["electricity", "charge", "grid", "gloves"]);

export type CaptionChunkOut = {
  words: { text: string; frame: number; accent?: boolean }[];
  start: number;
  end: number;
};

export const CAPTION_CHUNKS: CaptionChunkOut[] = (() => {
  type DraftWord = { text: string; frame: number; accent?: boolean };
  const chunks: { words: DraftWord[] }[] = [];
  let cur: DraftWord[] = [];
  let chars = 0;
  const flush = () => {
    if (cur.length) {
      chunks.push({ words: cur });
      cur = [];
      chars = 0;
    }
  };
  SEGS.forEach((seg, si) => {
    const tone = SHOTS[si].tone;
    seg.words.forEach((w) => {
      const frame = Math.round((seg.start + w.start) * FPS);
      const stripped = w.text.toLowerCase().replace(/[^a-z']/g, "");
      const accent = (tone === "hook" || tone === "reveal") && ACCENT_KEYWORDS.has(stripped);
      const addLen = chars === 0 ? w.text.length : chars + 1 + w.text.length;
      if (cur.length >= MAX_WORDS || addLen > MAX_CHARS) flush();
      cur.push(accent ? { text: w.text, frame, accent: true } : { text: w.text, frame });
      chars = cur.reduce((a, x) => a + x.text.length, 0) + (cur.length - 1);
      if (/[.!?]$/.test(w.text)) flush();
    });
  });
  flush();
  // Schedule: a chunk starts at its first word's frame and hands over at the
  // next chunk's start; the last chunk holds to the end of the film.
  return chunks.map((c, i) => ({
    words: c.words,
    start: c.words[0].frame,
    end: i + 1 < chunks.length ? chunks[i + 1].words[0].frame : TOTAL_FRAMES,
  }));
})();