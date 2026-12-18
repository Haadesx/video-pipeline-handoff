// Remotion configuration — pinned browser executable.
//
// Why: chrome-headless-shell 158 (the "remotion-v3" build Remotion downloads)
// currently stalls requestAnimationFrame on this Mac — the page loads and
// registerRoot runs (the "Loading root component" delayRender clears at 0 ms),
// but the rAF-gated continueRender in @remotion/studio/renderEntry never fires,
// so rendering dies with "Waiting for root component to load ... not cleared
// after 28000ms". Verified 2026-12-17 during stage R2: the pilot project
// (experiments/remotion-proof) rendered at 02:41 with CHS, failed identically
// by 03:16, while system Google Chrome renders the same compositions fine.
// Most likely cause: a display/occlusion state change making CHS windows
// treated as occluded (rAF throttling). If CHS recovers (reboot, display
// state), this pin can be removed.
import { Config } from "@remotion/cli/config";

Config.setBrowserExecutable("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome");