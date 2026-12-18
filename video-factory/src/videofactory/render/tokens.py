"""Design tokens — the one place the visual language is defined.

Every component reads colours, type and spacing from here, so a style change is
one edit and the generated compositions stay consistent. Values are the ones in
STYLE_GUIDE.md; the frame helpers keep the same proportions on a 9:16 canvas.
"""

from __future__ import annotations

from dataclasses import dataclass

# --- colour ---------------------------------------------------------------

COLORS = {
    "bg": "#0B0D10",
    "panel": "#14181D",
    "hairline": "#2A313A",
    "text": "#F2F5F8",
    "muted": "#9AA7B4",
    "accent": "#4CC2FF",
    "danger": "#FF6B6B",
    "success": "#54D6A0",
    "warn": "#FFB454",
}

SERIES_COLORS = {
    "accent": COLORS["accent"],
    "danger": COLORS["danger"],
    "success": COLORS["success"],
    "muted": COLORS["muted"],
}

# A dimmed hairline for diagram edges: readable as a line, never as text.
EDGE = "#3B444F"

# --- type -----------------------------------------------------------------

FONT_PROSE = '"Inter", system-ui, -apple-system, sans-serif'
FONT_MONO = '"JetBrains Mono", ui-monospace, monospace'

# px at 1920x1080. Body/comptroller text is 44; anything a viewer must read at
# playback speed is >= 44, metadata never drops below the 28 px style floor.
TYPE = {
    "display": 132,
    "h1": 76,
    "h2": 56,
    "lead": 48,
    "body": 44,
    "small": 38,
    "label": 32,
    "micro": 28,
}

BODY_MIN_PX = 44
CAPTION_MIN_PX = 40

# --- grid -----------------------------------------------------------------

MARGIN = 96
GUTTER = 24


@dataclass(frozen=True)
class Frame:
    """The canvas. 16:9 is the authoring resolution; 9:16 scales the grid."""

    width: int = 1920
    height: int = 1080

    @property
    def scale(self) -> float:
        return self.width / 1920

    def px(self, value: float) -> int:
        return int(round(value * self.scale))

    @property
    def margin(self) -> int:
        return self.px(MARGIN)

    @property
    def content_width(self) -> int:
        return self.width - 2 * self.margin

    @property
    def content_height(self) -> int:
        return self.height - 2 * self.margin


def frame_for(aspect: str) -> Frame:
    if aspect == "9:16":
        return Frame(width=1080, height=1920)
    return Frame()


# --- base stylesheet ------------------------------------------------------


def base_css(frame: Frame | None = None) -> str:
    frame = frame or Frame()
    template = """\
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body {
  width: @W@px; height: @H@px; overflow: hidden;
  background: #0B0D10;
}
body {
  font-family: @PROSE@;
  color: #F2F5F8;
  -webkit-font-smoothing: antialiased;
  text-rendering: geometricPrecision;
}
#root { position: relative; width: @W@px; height: @H@px; overflow: hidden; }

/* A timed scene. The fill lives on this child, never on the composition root:
   the producer's frame compositing drops a root-level background. */
.clip { position: absolute; inset: 0; }
.vf-bg {
  position: absolute; inset: 0;
  background-color: #0B0D10;
  background-image: linear-gradient(180deg, #0E1218 0%, #0B0D10 62%);
}
.vf-bg::after {
  content: ""; position: absolute; left: 0; right: 0; top: 0; height: 2px;
  background: linear-gradient(90deg, rgba(76,194,255,0.55) 0%, rgba(42,49,58,0) 55%);
}

/* Ordinary component layer: the 96 px outer margin. */
.vf-layer { position: absolute; inset: @M@px @M@px 250px @M@px; padding: 0; display: flex; }
.vf-layer--primary { z-index: 1; }
/* Extra layers sit above the primary, in the band above the caption plate. */
.vf-layer--extra { inset: @M@px @M@px 250px @M@px; padding: 0; z-index: 2; }
/* Captions sit on the frame itself, above every content layer. */
.vf-layer--caption { position: absolute; inset: 0; padding: 0; z-index: 3; pointer-events: none; }

/* A component fills its layer. */
.vf-c { position: relative; width: 100%; height: 100%; display: flex; }
"""
    return (
        template.replace("@W@", str(frame.width))
        .replace("@H@", str(frame.height))
        .replace("@M@", str(frame.margin))
        .replace("@PROSE@", FONT_PROSE)
    )
