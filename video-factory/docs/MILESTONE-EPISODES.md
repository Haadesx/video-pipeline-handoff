# Milestone episodes — three technology explainers (2026-12-02)

Pinned topics for the first end-to-end benchmark. The pipeline still generates the script and
the scene spec; these are the editorial constraints and the source ledger the fact-check stage
must be able to re-find. All three are 1080×1920, 30 fps, 32–58 s, narration + burned captions.

## 1. `wifi-airtime` — HyperFrames (dark technical diagrams)

**Topic:** Why your Wi-Fi slows down when everyone else is streaming.
**Hook direction:** "Your Wi-Fi isn't slow. It's waiting in line."
**Tension:** bandwidth is sold as a number, but Wi-Fi performance is decided by *airtime* on a
shared radio channel; one slow client can consume as much airtime as many fast ones.
**Visual beats:** router + three clients (one at 1 Mbps, two at 100 Mbps); an airtime timeline
where the slow client's block is 100× longer for the same payload; a second timeline with
airtime fairness enabled; final kinetic line.
**Claims to verify:**
- Wi-Fi uses a shared radio medium and transmits at varying rates; regulating airtime makes
  more sense than regulating egress bandwidth (Cisco ATF Deployment Guide).
- Lower data rates require more airtime and can reduce overall cell capacity (Cisco Enterprise
  Best Practices for iOS/iPadOS/macOS on Cisco WLAN).
- Clients remaining connected at lower data rates can negatively affect other clients sharing
  the spectrum (Meraki Wireless for Enterprise Best Practices — RF Design).
- Illustrative arithmetic (label on screen): 1 MB at 1 Mbps = 8 s of airtime; at 100 Mbps = 0.08 s.
**Sources:**
- https://www.cisco.com/c/en/us/td/docs/wireless/technology/mesh/8-4/b_Air_Time_Fairness_ATF_Deployment_Guide_rel_8_4.html
- https://www.cisco.com/c/en/us/products/collateral/wireless/access-points/enterprise-best-practices-ios-ipados-wp.html
- https://documentation.meraki.com/Platform_Management/Dashboard_Administration/Design_and_Configure/Architectures_and_Best_Practices/Meraki_Wireless_for_Enterprise_Best_Practices/Meraki_Wireless_for_Enterprise_Best_Practices_-_RF_Design

## 2. `token-economics` — Remotion (light editorial data-viz)

**Topic:** Why the same words cost 50× less when the model can cache them.
**Hook direction:** "Two identical paragraphs. One costs fifty times more."
**Tension:** token prices are not one number; the same prompt prefix is billed at a cache-hit
rate (~$0.006/1M) or a cache-miss rate (~$0.30/1M), and a cache hit requires an exact prefix
match, so changing the beginning of a prompt can invalidate the cheap path.
**Visual beats:** two prompt cards (same body, different opening); a line chart of cost per
10 turns with and without cache hits; a fact box with the exact prices; the exact-prefix rule
(A+B then A+C misses; the common A is only persisted for a later A+D); closing kinetic line.
**Claims to verify (as of 2026-12-02, DeepSeek official pricing):**
- deepseek-flash per 1M tokens, peak: cache-hit input $0.006, cache-miss input $0.30, output $1.20;
  off-peak is half (cache-hit $0.003, cache-miss $0.15, output $0.60).
- Peak hours are 01:00–04:00 and 06:00–10:00 UTC Monday–Friday (excluding Chinese public holidays).
- Context caching is enabled by default; a hit requires fully matching a persisted cache prefix
  unit; A+B then A+C cannot hit the A+B unit.
**Sources:**
- https://api-docs.deepseek.com/quick_start/pricing/
- https://api-docs.deepseek.com/guides/kv_cache/
**Note:** the video compares API list prices, not the operator's OpenCode subscription, whose
marginal per-token cost is flat. State that distinction on screen or in the description.

## 3. `anycast-dns` — FFmpeg (field-notes terminal/screencast)

**Topic:** How one IP address can be in 1,900 places at once.
**Hook direction:** "The internet's most important address doesn't have a location."
**Tension:** an IP address sounds like a single destination, but anycast advertises the same
address from many independent sites; BGP routing sends each query to a nearby instance, and a
failed site withdraws its route.
**Visual beats:** terminal `dig` showing a root server address; a "one address, many cities"
node map; route withdrawal animation; a packet path that resolves locally; closing line.
**Claims to verify:**
- Anycast: one IP address is assigned to multiple servers; DNS queries typically go to the
  closest available instance (Cloudflare Learning).
- Anycast services advertise a stable service address from multiple independent nodes via
  routing (RFC 4786).
- The 13 root server addresses are served by about 1,954 instances as of 2025-12-05
  (Wikipedia, citing root-servers.org); root-servers.org describes service from "thousands of sites".
- Label the instance count with its date; never present a moving number as permanent.
**Sources:**
- https://www.cloudflare.com/learning/dns/what-is-anycast-dns/
- https://www.rfc-editor.org/rfc/rfc4786.html
- https://en.wikipedia.org/wiki/Root_name_server
- https://root-servers.org/faq/

## Benchmark protocol

Per episode, record: stage wall time (trend/strategy/script/factcheck/storyboard/narrate/
captions/compose/render/verify/approval/learn), CPU seconds, peak RSS, TTS real-time factor,
render wall time, output bytes, LLM tokens and cost, and the QA report. Use the same Mac
(M2 Max, 32 GB) and the same 30 fps / 1080×1920 target. Do not compare a draft preset against a
final preset; all three are final.

## Acceptance

- Three `artifacts/final.mp4`, 32–58 s, 1080×1920, 30 fps, yuv420p.
- −14 LUFS ±1, true peak ≤ −1 dBTP, A/V offset ≤100 ms, no black frame >0.5 s.
- Caption coverage ≥0.90; contact sheet inspected at 6 timestamps.
- Fact-check: zero contradicted/unsupported major claims; source URLs in the report.
- Approval request exists locally; no publish call is made (`SKIPPED_BY_POLICY`).
- One Hindsight memory per episode, recallable by channel tag.
