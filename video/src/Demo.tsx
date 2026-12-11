import type { ReactNode } from "react";
import { AbsoluteFill, Easing, Img, Series, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { C, Copy, Feature, Logo, Narration, Reveal, Scene, Shot, clamp } from "./Launch";

// The three-minute walkthrough: the problem, the whole workflow step by step,
// what runs underneath, and what comes next. Scene lengths in frames at 30 fps.
const D = {
  hook: 180,
  problem: 360,
  whyNow: 240,
  brand: 180,
  flow: 390,
  upload: 390,
  triage: 360,
  doctor: 480,
  owner: 420,
  escalate: 390,
  phone: 420,
  dash: 360,
  cal: 330,
  hood: 390,
  next: 300,
  close: 210,
};
export const DEMO_FRAMES = Object.values(D).reduce((a, b) => a + b, 0); // 5400 = 3:00

const SKY = "#6aabf1";
const kicker = { fontSize: 32, letterSpacing: 5, textTransform: "uppercase" as const, color: "#8fb8f2", fontWeight: 600 };

// ---------- 1. Hook ----------
const Hook = () => {
  const frame = useCurrentFrame();
  const scan = interpolate(frame, [24, 100], [0, 100], { ...clamp, easing: Easing.inOut(Easing.cubic) });
  return (
    <Scene length={D.hook} bg={C.night}>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", color: "#fff", textAlign: "center" }}>
        <Reveal at={6} style={kicker}>Chest X-ray screening for TB</Reveal>
        <Reveal at={18} style={{ fontSize: 104, fontWeight: 750, letterSpacing: -3, lineHeight: 1.08, marginTop: 28 }}>
          AI can flag an X-ray
          <br />
          in <span style={{ color: SKY }}>seconds</span>.
        </Reveal>
        <div style={{ width: 900, height: 6, borderRadius: 3, background: "rgba(255,255,255,0.12)", marginTop: 64, overflow: "hidden" }}>
          <div style={{ width: `${scan}%`, height: "100%", background: SKY, borderRadius: 3 }} />
        </div>
        <Reveal at={108} style={{ fontSize: 46, color: "#c9d3e3", marginTop: 44, fontWeight: 500 }}>
          But a flag is only the first step.
        </Reveal>
      </AbsoluteFill>
    </Scene>
  );
};

// ---------- 2. The problem ----------
const Problem = () => {
  const frame = useCurrentFrame();
  const LOST = 56;
  const lostNow = Math.round(interpolate(frame, [60, 170], [0, LOST], { ...clamp, easing: Easing.out(Easing.quad) }));
  const order = Array.from({ length: 100 }, (_, i) => (i * 37 + 11) % 100); // fixed shuffle
  const rank = new Map(order.map((person, i) => [person, i]));
  const reasons = ["No owner for the next step", "No deadline", "Nobody notices"];
  return (
    <Scene length={D.problem} bg={C.night}>
      <AbsoluteFill style={{ flexDirection: "row", alignItems: "center", padding: "0 130px", gap: 110, color: "#fff" }}>
        <div style={{ flex: 1 }}>
          <Reveal at={6} style={kicker}>The gap nobody owns</Reveal>
          <Reveal at={18}>
            <div style={{ fontSize: 240, fontWeight: 800, letterSpacing: -10, lineHeight: 1, marginTop: 14, color: "#ff8a80", fontVariantNumeric: "tabular-nums" }}>{lostNow}%</div>
          </Reveal>
          <Reveal at={44} style={{ fontSize: 48, fontWeight: 600, lineHeight: 1.25, marginTop: 8, maxWidth: 760 }}>
            of people with suspected TB never got the next test.
          </Reveal>
          <Reveal at={178} style={{ fontSize: 26, color: "#9aa7bd", marginTop: 14 }}>One programme in Bihar, India.</Reveal>
          <div style={{ display: "flex", gap: 14, marginTop: 34, flexWrap: "wrap" }}>
            {reasons.map((r, i) => (
              <Reveal key={r} at={210 + i * 26} style={{ padding: "12px 22px", borderRadius: 999, border: "2px solid rgba(255,138,128,0.6)", color: "#ffb4ad", fontSize: 28, fontWeight: 600 }}>
                {r}
              </Reveal>
            ))}
          </div>
        </div>
        <Reveal at={28} style={{ display: "grid", gridTemplateColumns: "repeat(10, 46px)", gap: 20 }}>
          {Array.from({ length: 100 }, (_, i) => {
            const gone = (rank.get(i) ?? 0) < lostNow;
            return (
              <div key={i} style={{ width: 46, height: 46, borderRadius: "50%", background: gone ? "rgba(255,138,128,0.16)" : SKY, border: gone ? "2px solid rgba(255,138,128,0.55)" : "2px solid transparent", transform: `scale(${gone ? 0.72 : 1})` }} />
            );
          })}
        </Reveal>
      </AbsoluteFill>
    </Scene>
  );
};

// ---------- 3. Why now ----------
const WhyNow = () => (
  <Scene length={D.whyNow} bg={C.night}>
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", color: "#fff", textAlign: "center", padding: "0 160px" }}>
      <Reveal at={6} style={kicker}>Where the work is</Reveal>
      <Reveal at={20} until={118} style={{ fontSize: 76, fontWeight: 750, letterSpacing: -2, lineHeight: 1.15, marginTop: 30 }}>
        Reading the X-ray is being solved.
        <div style={{ fontSize: 38, fontWeight: 500, color: "#9aa7bd", marginTop: 22, letterSpacing: 0 }}>
          India's TB programme already uses AI X-ray reading in its screening campaigns.
        </div>
      </Reveal>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", padding: "0 160px" }}>
        <Reveal at={122} style={{ fontSize: 92, fontWeight: 800, letterSpacing: -3, lineHeight: 1.12, marginTop: 60 }}>
          What happens <span style={{ color: SKY }}>after the flag</span>
          <br />
          is not.
        </Reveal>
      </AbsoluteFill>
    </AbsoluteFill>
  </Scene>
);

// ---------- 4. Brand ----------
const Brand = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame: frame - 8, fps, config: { damping: 12, stiffness: 140 } });
  return (
    <Scene length={D.brand} bg="#ffffff">
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", textAlign: "center" }}>
        <div style={{ transform: `scale(${pop})` }}><Logo size={170} /></div>
        <Reveal at={22} style={{ fontSize: 132, fontWeight: 800, letterSpacing: -4, marginTop: 30 }}>Followthrough</Reveal>
        <Reveal at={44} style={{ fontSize: 46, color: C.ink2, marginTop: 14, lineHeight: 1.3 }}>
          From an AI flag to a confirmed diagnosis and treatment,
          <br />
          <b style={{ color: C.brand }}>with nobody lost in between.</b>
        </Reveal>
        <Reveal at={92} style={{ fontSize: 30, color: C.muted, marginTop: 34 }}>The workflow around any AI reader.</Reveal>
      </AbsoluteFill>
    </Scene>
  );
};

// ---------- 5. How it works ----------
const Flow = () => {
  const frame = useCurrentFrame();
  const steps: [string, string][] = [
    ["Upload X-ray", "Radiographer"],
    ["AI reads it", "Site threshold"],
    ["Doctor's read", "Doctor"],
    ["Referred", "Health worker"],
    ["Sample collected", "Health worker"],
    ["Confirmed", "Health worker"],
    ["Treatment started", "Done"],
  ];
  const W = 232;
  return (
    <Scene length={D.flow} bg={C.night}>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", color: "#fff" }}>
        <Reveal at={6} style={kicker}>How it works</Reveal>
        <Reveal at={16} style={{ fontSize: 68, fontWeight: 780, letterSpacing: -2, marginTop: 18, marginBottom: 80, textAlign: "center" }}>
          A named owner and a deadline at <span style={{ color: SKY }}>every step</span>.
        </Reveal>
        <div style={{ display: "flex" }}>
          {steps.map(([name, who], i) => {
            const at = 50 + i * 30;
            const p = interpolate(frame, [at, at + 16], [0, 1], clamp);
            const last = i === steps.length - 1;
            return (
              <div key={name} style={{ width: W, textAlign: "center", position: "relative", opacity: 0.25 + 0.75 * p }}>
                {i > 0 && (
                  <div style={{ position: "absolute", top: 29, left: -W / 2 + 30, width: W - 60, height: 4, background: "rgba(255,255,255,0.14)" }}>
                    <div style={{ width: `${p * 100}%`, height: "100%", background: SKY }} />
                  </div>
                )}
                <div style={{ width: 62, height: 62, borderRadius: "50%", margin: "0 auto", display: "grid", placeItems: "center", fontSize: 26, fontWeight: 800, background: p > 0.5 ? (last ? "#4cc38a" : SKY) : "transparent", color: C.night, border: `3px solid ${p > 0.5 ? "transparent" : "rgba(255,255,255,0.3)"}`, transform: `scale(${0.8 + 0.2 * p})` }}>
                  {p > 0.5 ? i + 1 : ""}
                </div>
                <div style={{ fontSize: 27, fontWeight: 700, marginTop: 18 }}>{name}</div>
                <div style={{ fontSize: 21, color: "#9aa7bd", marginTop: 6 }}>{who}</div>
              </div>
            );
          })}
        </div>
        <Reveal at={280} style={{ marginTop: 74, display: "flex", alignItems: "center", gap: 18, fontSize: 30, color: "#ffb4ad", fontWeight: 600 }}>
          <span style={{ padding: "10px 20px", borderRadius: 999, border: "2px dashed rgba(255,138,128,0.7)" }}>Deadline missed</span>
          <span style={{ color: "#9aa7bd" }}>→</span>
          <span>Supervisor</span>
          <span style={{ color: "#9aa7bd" }}>→</span>
          <span>Programme officer</span>
          <span style={{ color: "#9aa7bd" }}>→</span>
          <span style={{ color: "#8fe0b4" }}>Reopened where it stopped</span>
        </Reveal>
      </AbsoluteFill>
    </Scene>
  );
};

// ---------- feature scenes ----------
const Upload = () => (
  <Feature length={D.upload} copy={<Copy step="1" kicker="Upload and read" title={<>X-ray in.<br />Read in under<br />a minute.</>} points={["Find or register the person, then upload the film", "Automatic checks reject unusable images for a re-take", "Any partner AI reader can plug in through the API"]} />}>
    <Shot src="new-screening.png" width={1040} height={650} length={D.upload} />
  </Feature>
);

const Triage = () => (
  <Feature length={D.triage} copy={<Copy step="2" kicker="Site-calibrated triage" title={<>One threshold<br />does not fit<br />every clinic.</>} points={["Each site sets its own threshold for each AI reader", "Lower thresholds for people aged 60+ or previously treated, whom AI under-detects", "Every version is kept, with who set it and why"]} />}>
    <Shot src="thresholds.png" width={1040} height={650} length={D.triage} />
  </Feature>
);

/** Two screens of the same page: the AI result hidden, then opened. */
const Doctor = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame: frame - 8, fps, config: { damping: 200 } });
  const shown = interpolate(frame, [230, 250], [0, 1], clamp);
  const click = interpolate(frame, [205, 232], [0, 1], clamp);
  const label = shown > 0.5 ? "The doctor opens the AI result. That choice is recorded." : "The AI result stays hidden while the doctor reads the film.";
  return (
    <Feature length={D.doctor} copy={<Copy step="3" kicker="The doctor decides" title={<>Own view first.<br />AI second.</>} points={["Hidden until opened, to limit automation bias", "Score, threshold and a heatmap of where the AI looked", "Disagreeing needs a reason; every read is recorded"]} />}>
      <div style={{ opacity: enter, transform: `translateX(${(1 - enter) * 120}px)` }}>
        <div style={{ width: 1040, height: 650, borderRadius: 22, overflow: "hidden", background: "#fff", border: `1px solid ${C.line}`, boxShadow: "0 40px 90px rgba(20,26,38,0.22)", position: "relative" }}>
          <Img src={staticFile("ai-hidden.png")} style={{ width: "100%", display: "block" }} />
          <Img src={staticFile("ai-shown.png")} style={{ width: "100%", display: "block", position: "absolute", inset: 0, opacity: shown }} />
          {/* A tap on "Show AI result" just before the reveal. */}
          <div style={{ position: "absolute", left: 742, top: 512, width: 70, height: 70, marginLeft: -35, marginTop: -35, borderRadius: "50%", border: `4px solid ${C.brand}`, opacity: click > 0 && click < 1 ? 1 - click : 0, transform: `scale(${0.4 + click * 1.4})` }} />
        </div>
        <div style={{ marginTop: 22, textAlign: "center", fontSize: 28, fontWeight: 600, color: shown > 0.5 ? C.brandInk : C.ink2 }}>{label}</div>
      </div>
    </Feature>
  );
};

const Owner = () => (
  <Feature length={D.owner} copy={<Copy step="4" kicker="Owners and deadlines" title={<>Every step has<br />a name and a date.</>} points={["A tracker shows how far each person has got", "One tap records the next step and hands the case on", "Every change is written to an audit trail"]} />}>
    <Shot src="health-worker-case.png" width={1000} height={860} panTo={150} length={D.owner} />
  </Feature>
);

const Escalate = () => (
  <Feature length={D.escalate} copy={<Copy step="5" kicker="Nobody slips away quietly" title={<>Missed deadlines<br />get louder.</>} points={["First to the health worker's supervisor", "Then to the programme officer, marked lost", "A lost case is reopened exactly where it stopped"]} />}>
    <Shot src="lost-case.png" width={1040} height={650} length={D.escalate} />
  </Feature>
);

const Phone = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const bubble = spring({ frame: frame - 130, fps, config: { damping: 14, stiffness: 120 } });
  const hindi = spring({ frame: frame - 230, fps, config: { damping: 14, stiffness: 120 } });
  const card = { background: "#fff", border: `1px solid ${C.line}`, padding: "22px 26px", fontSize: 26, lineHeight: 1.45, boxShadow: "0 18px 40px rgba(20,26,38,0.12)" };
  return (
    <Feature length={D.phone} copy={<Copy step="6" kicker="In the field" title={<>Built for phones.<br />Safe for patients.</>} points={["Health workers see what is due, soonest first", "Reminders in English and Hindi", "Every message is checked: no disease, no test, no result"]} />}>
      <div style={{ display: "flex", alignItems: "center", gap: 50 }}>
        <div style={{ borderRadius: 54, padding: 14, background: C.ink, boxShadow: "0 40px 90px rgba(20,26,38,0.3)" }}>
          <div style={{ width: 380, height: 822, borderRadius: 42, overflow: "hidden", background: "#fff" }}>
            <Img src={staticFile("phone-tasks.png")} style={{ width: "100%", display: "block" }} />
          </div>
        </div>
        <div style={{ width: 450 }}>
          <div style={{ transform: `scale(${bubble})`, transformOrigin: "left center", opacity: bubble }}>
            <div style={{ fontSize: 22, color: C.muted, fontWeight: 600, marginBottom: 10 }}>Text message</div>
            <div style={{ ...card, borderRadius: "26px 26px 26px 6px" }}>Namaste Asha. This is City Health Centre. Please visit Room 4 on Monday for your follow-up appointment.</div>
          </div>
          <div style={{ transform: `scale(${hindi})`, transformOrigin: "left center", opacity: hindi, marginTop: 22 }}>
            <div style={{ ...card, borderRadius: "26px 26px 26px 6px" }}>नमस्ते आशा। यह सिटी हेल्थ सेंटर से संदेश है। कृपया अपनी फॉलो-अप मुलाकात के लिए सोमवार को कमरा 4 आएँ।</div>
            <div style={{ marginTop: 16, fontSize: 22, color: C.good, fontWeight: 700 }}>Anyone can read a phone screen. The message gives nothing away.</div>
          </div>
        </div>
      </div>
    </Feature>
  );
};

const Dash = () => (
  <Feature length={D.dash} copy={<Copy step="7" kicker="For the programme" title={<>See where<br />people drop off.</>} points={["From flagged to treatment started, step by step", "Who is past deadline right now", "How every closed case ended"]} />}>
    <Shot src="dashboard.png" width={1040} height={650} length={D.dash} />
  </Feature>
);

const Cal = () => (
  <Feature length={D.cal} copy={<Copy step="8" kicker="Calibration" title={<>Thresholds from<br />your own data.</>} points={["Sensitivity and specificity with 95% confidence intervals", "Checked against the WHO targets for a triage test", "A suggested rule to review, never applied silently"]} />}>
    <Shot src="calibration.png" width={1040} height={650} length={D.cal} />
  </Feature>
);

// ---------- 14. Under the hood ----------
const Hood = () => {
  const cards: [string, string][] = [
    ["Serverless", "AWS in Mumbai. A few dollars a month when idle; scales with screening camps."],
    ["Private by design", "The database has no route to the internet. Images open through short-lived links."],
    ["141 automated tests", "Plus browser tests, strict type checks and security scanning on every change."],
    ["Ships itself", "Every change that passes the checks is deployed automatically. No stored cloud keys."],
    ["Audit trail", "Every read, hand-off, escalation and message is recorded and never edited."],
    ["Open source", "MIT licence. Reader-agnostic: bring a TB-validated AI reader."],
  ];
  return (
    <Scene length={D.hood} bg={C.bg}>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", padding: "0 120px" }}>
        <Reveal at={6} style={{ ...kicker, color: C.brandInk }}>Under the hood</Reveal>
        <Reveal at={16} style={{ fontSize: 68, fontWeight: 780, letterSpacing: -2, marginTop: 16, marginBottom: 50 }}>Built to be run, not just demoed.</Reveal>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 26, width: "100%" }}>
          {cards.map(([title, text], i) => (
            <Reveal key={title} at={44 + i * 24} style={{ background: "#fff", border: `1px solid ${C.line}`, borderRadius: 20, padding: "30px 32px", boxShadow: "0 10px 30px rgba(20,26,38,0.06)", minHeight: 210 }}>
              <div style={{ fontSize: 36, fontWeight: 780, color: C.brand, letterSpacing: -0.5 }}>{title}</div>
              <div style={{ fontSize: 26, lineHeight: 1.4, color: C.ink2, marginTop: 12 }}>{text}</div>
            </Reveal>
          ))}
        </div>
      </AbsoluteFill>
    </Scene>
  );
};

// ---------- 15. What's next ----------
const Next = () => {
  const items: [string, string][] = [
    ["Now", "Working prototype, live on AWS, with synthetic data"],
    ["Next", "Service-desk tickets with SLA timers for every flagged case"],
    ["Then", "Voice reminders that book the follow-up, without naming the disease"],
    ["Goal", "A first pilot with an NGO or private screening network"],
  ];
  return (
    <Scene length={D.next} bg={C.night}>
      <AbsoluteFill style={{ justifyContent: "center", padding: "0 220px", color: "#fff" }}>
        <Reveal at={6} style={kicker}>What comes next</Reveal>
        <div style={{ marginTop: 40, display: "grid", gap: 30 }}>
          {items.map(([when, what], i) => (
            <Reveal key={when} at={24 + i * 32} style={{ display: "flex", alignItems: "center", gap: 34 }}>
              <span style={{ width: 150, fontSize: 34, fontWeight: 800, color: i === 0 ? "#8fe0b4" : SKY }}>{when}</span>
              <span style={{ fontSize: 44, fontWeight: 600, lineHeight: 1.25 }}>{what}</span>
            </Reveal>
          ))}
        </div>
        <Reveal at={170} style={{ fontSize: 26, color: "#9aa7bd", marginTop: 50 }}>
          Before any real patient: a TB-validated reader, and legal and regulatory review.
        </Reveal>
      </AbsoluteFill>
    </Scene>
  );
};

// ---------- 16. Close ----------
const Close = () => {
  const frame = useCurrentFrame();
  const steps = ["Flagged", "Referred", "Sample collected", "Confirmed", "Treatment started"];
  const progress = interpolate(frame, [16, 84], [0, steps.length], { ...clamp, easing: Easing.inOut(Easing.cubic) });
  return (
    <Scene length={D.close} bg={C.night}>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", color: "#fff", textAlign: "center" }}>
        <div style={{ display: "flex", alignItems: "flex-start", marginBottom: 80 }}>
          {steps.map((s, i) => {
            const done = progress >= i + 1;
            return (
              <div key={s} style={{ width: 290, position: "relative" }}>
                {i > 0 && (
                  <div style={{ position: "absolute", top: 21, left: -145, width: 290, height: 4, background: "rgba(255,255,255,0.16)" }}>
                    <div style={{ width: `${Math.max(0, Math.min(1, progress - i + 1)) * 100}%`, height: "100%", background: SKY }} />
                  </div>
                )}
                <div style={{ position: "relative", width: 46, height: 46, borderRadius: "50%", margin: "0 auto", background: done ? SKY : C.night, border: `3px solid ${done ? SKY : "rgba(255,255,255,0.3)"}`, display: "grid", placeItems: "center" }}>
                  {done && (
                    <svg width="26" height="26" viewBox="0 0 24 24">
                      <path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke={C.night} strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  )}
                </div>
                <div style={{ marginTop: 16, fontSize: 25, fontWeight: 600, color: done ? "#fff" : "#8b98ae" }}>{s}</div>
              </div>
            );
          })}
        </div>
        <Reveal at={10} style={{ display: "flex", alignItems: "center", gap: 22 }}>
          <Logo size={84} />
          <span style={{ fontSize: 88, fontWeight: 800, letterSpacing: -3 }}>Followthrough</span>
        </Reveal>
        <Reveal at={70} style={{ fontSize: 58, fontWeight: 700, marginTop: 26, color: SKY, letterSpacing: -1 }}>Nobody lost in between.</Reveal>
        <Reveal at={90} style={{ fontSize: 32, color: "#c9d3e3", marginTop: 34 }}>Open source · github.com/Dupahar/followthrough</Reveal>
        <Reveal at={102} style={{ fontSize: 24, color: "#9aa7bd", marginTop: 26 }}>Prototype. Decision support only, not for clinical use. All data shown is synthetic.</Reveal>
      </AbsoluteFill>
    </Scene>
  );
};

const scenes: [number, () => ReactNode][] = [
  [D.hook, Hook], [D.problem, Problem], [D.whyNow, WhyNow], [D.brand, Brand], [D.flow, Flow], [D.upload, Upload],
  [D.triage, Triage], [D.doctor, Doctor], [D.owner, Owner], [D.escalate, Escalate], [D.phone, Phone], [D.dash, Dash],
  [D.cal, Cal], [D.hood, Hood], [D.next, Next], [D.close, Close],
];

export const Demo = ({ narrated = false }: { narrated?: boolean }) => (
  <AbsoluteFill style={{ background: C.night }}>
    {narrated && <Narration set="demo" lengths={Object.values(D)} />}
    <Series>
      {scenes.map(([length, Component], i) => (
        <Series.Sequence key={i} durationInFrames={length}>
          <Component />
        </Series.Sequence>
      ))}
    </Series>
  </AbsoluteFill>
);
