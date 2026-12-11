import type { CSSProperties, ReactNode } from "react";
import { AbsoluteFill, Audio, Easing, Img, Sequence, Series, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";

// The product's own palette and type, so the video and the app look like one thing.
export const C = {
  ink: "#141a26",
  ink2: "#3d4656",
  muted: "#5b6578",
  line: "#e3e7ee",
  bg: "#f4f6f9",
  brand: "#1b64be",
  brandInk: "#0f4a96",
  tint: "#e9f1fc",
  crit: "#c42f30",
  good: "#11712a",
  goodBg: "#e6f5e9",
  night: "#0b1220",
};
export const FONT = 'system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", Arial, sans-serif';
export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
export const ease = Easing.bezier(0.16, 1, 0.3, 1);

// Scene lengths in frames at 30 fps.
const D = { hook: 120, problem: 225, brand: 120, doctor: 210, owner: 210, phone: 225, dash: 180, cal: 150, close: 180 };
export const TOTAL_FRAMES = Object.values(D).reduce((a, b) => a + b, 0);

/** Fade and rise in from `start`; optionally fade out before `end`. */
const useReveal = (start: number, end?: number) => {
  const frame = useCurrentFrame();
  const inP = interpolate(frame, [start, start + 18], [0, 1], { ...clamp, easing: ease });
  const outP = end === undefined ? 1 : interpolate(frame, [end - 10, end], [1, 0], clamp);
  return { opacity: inP * outP, transform: `translateY(${(1 - inP) * 36}px)` };
};

export const Reveal = ({ at, until, children, style }: { at: number; until?: number; children: ReactNode; style?: CSSProperties }) => (
  <div style={{ ...useReveal(at, until), ...style }}>{children}</div>
);

/** Every scene cross-fades at its edges so cuts feel soft. */
export const Scene = ({ length, bg, children }: { length: number; bg: string; children: ReactNode }) => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, 10, length - 10, length], [0, 1, 1, 0], clamp);
  return (
    <AbsoluteFill style={{ background: bg, fontFamily: FONT, color: C.ink }}>
      <AbsoluteFill style={{ opacity }}>{children}</AbsoluteFill>
    </AbsoluteFill>
  );
};

export const Logo = ({ size }: { size: number }) => (
  <svg width={size} height={size} viewBox="0 0 32 32">
    <rect width="32" height="32" rx="8" fill={C.brand} />
    <path d="M8 17.5l5 5L24 10" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

// ---------- 1. Hook ----------
const Hook = () => {
  const frame = useCurrentFrame();
  const scan = interpolate(frame, [20, 80], [0, 100], { ...clamp, easing: Easing.inOut(Easing.cubic) });
  return (
    <Scene length={D.hook} bg={C.night}>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", color: "#fff", textAlign: "center" }}>
        <Reveal at={6} style={{ fontSize: 34, letterSpacing: 6, textTransform: "uppercase", color: "#8fb8f2", fontWeight: 600 }}>
          Chest X-ray screening
        </Reveal>
        <Reveal at={16} style={{ fontSize: 104, fontWeight: 750, letterSpacing: -3, lineHeight: 1.08, marginTop: 28, maxWidth: 1500 }}>
          AI can flag an X-ray
          <br />
          in <span style={{ color: "#6aabf1" }}>seconds</span>.
        </Reveal>
        <div style={{ width: 900, height: 6, borderRadius: 3, background: "rgba(255,255,255,0.12)", marginTop: 64, overflow: "hidden" }}>
          <div style={{ width: `${scan}%`, height: "100%", background: "#6aabf1", borderRadius: 3 }} />
        </div>
        <Reveal at={84} style={{ fontSize: 44, color: "#c9d3e3", marginTop: 44, fontWeight: 500 }}>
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
  const lostNow = Math.round(interpolate(frame, [50, 140], [0, LOST], { ...clamp, easing: Easing.out(Easing.quad) }));
  // A fixed shuffle, so the same people drop out on every render.
  const order = Array.from({ length: 100 }, (_, i) => (i * 37 + 11) % 100);
  const rank = new Map(order.map((person, i) => [person, i]));
  return (
    <Scene length={D.problem} bg={C.night}>
      <AbsoluteFill style={{ flexDirection: "row", alignItems: "center", padding: "0 130px", gap: 110, color: "#fff" }}>
        <div style={{ flex: 1 }}>
          <Reveal at={6} style={{ fontSize: 32, letterSpacing: 5, textTransform: "uppercase", color: "#8fb8f2", fontWeight: 600 }}>
            The gap nobody owns
          </Reveal>
          <Reveal at={18}>
            <div style={{ fontSize: 250, fontWeight: 800, letterSpacing: -10, lineHeight: 1, marginTop: 18, color: "#ff8a80", fontVariantNumeric: "tabular-nums" }}>
              {lostNow}%
            </div>
          </Reveal>
          <Reveal at={40} style={{ fontSize: 50, fontWeight: 600, lineHeight: 1.25, marginTop: 8, maxWidth: 760 }}>
            of people with suspected TB never got the next test.
          </Reveal>
          <Reveal at={150} style={{ fontSize: 30, color: "#9aa7bd", marginTop: 30, maxWidth: 760, lineHeight: 1.4 }}>
            One programme in Bihar. Nobody owned the next step, deadlines slipped, and nobody noticed.
          </Reveal>
        </div>
        <Reveal at={24} style={{ display: "grid", gridTemplateColumns: "repeat(10, 46px)", gap: 20 }}>
          {Array.from({ length: 100 }, (_, i) => {
            const gone = (rank.get(i) ?? 0) < lostNow;
            return (
              <div
                key={i}
                style={{
                  width: 46,
                  height: 46,
                  borderRadius: "50%",
                  background: gone ? "rgba(255,138,128,0.16)" : "#6aabf1",
                  border: gone ? "2px solid rgba(255,138,128,0.55)" : "2px solid transparent",
                  transform: `scale(${gone ? 0.72 : 1})`,
                }}
              />
            );
          })}
        </Reveal>
      </AbsoluteFill>
    </Scene>
  );
};

// ---------- 3. Brand ----------
const Brand = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame: frame - 6, fps, config: { damping: 12, stiffness: 140 } });
  return (
    <Scene length={D.brand} bg="#ffffff">
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", textAlign: "center" }}>
        <div style={{ transform: `scale(${pop})` }}>
          <Logo size={170} />
        </div>
        <Reveal at={18} style={{ fontSize: 132, fontWeight: 800, letterSpacing: -4, marginTop: 30 }}>
          Followthrough
        </Reveal>
        <Reveal at={36} style={{ fontSize: 46, color: C.ink2, marginTop: 14, maxWidth: 1300, lineHeight: 1.3 }}>
          From an AI flag to a confirmed diagnosis and treatment,
          <br />
          <b style={{ color: C.brand }}>with nobody lost in between.</b>
        </Reveal>
      </AbsoluteFill>
    </Scene>
  );
};

// ---------- feature scenes ----------
/** A screenshot in a window frame, slowly panning down a tall page. */
export const Shot = ({ src, width, height, panTo = 0, length }: { src: string; width: number; height: number; panTo?: number; length: number }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame: frame - 8, fps, config: { damping: 200 } });
  const pan = interpolate(frame, [40, length - 20], [0, panTo], { ...clamp, easing: Easing.inOut(Easing.cubic) });
  return (
    <div
      style={{
        width,
        height,
        borderRadius: 22,
        overflow: "hidden",
        background: "#fff",
        border: `1px solid ${C.line}`,
        boxShadow: "0 40px 90px rgba(20,26,38,0.22), 0 6px 18px rgba(20,26,38,0.08)",
        transform: `translateX(${(1 - enter) * 120}px) scale(${0.96 + enter * 0.04})`,
        opacity: enter,
      }}
    >
      <Img src={staticFile(src)} style={{ width: "100%", display: "block", transform: `translateY(-${pan}px)` }} />
    </div>
  );
};

export const Copy = ({ step, kicker, title, points }: { step: string; kicker: string; title: ReactNode; points: string[] }) => (
  <div style={{ width: 640 }}>
    <Reveal at={4} style={{ display: "flex", alignItems: "center", gap: 16 }}>
      <span style={{ width: 54, height: 54, borderRadius: "50%", background: C.brand, color: "#fff", display: "grid", placeItems: "center", fontSize: 26, fontWeight: 700 }}>
        {step}
      </span>
      <span style={{ fontSize: 26, letterSpacing: 4, textTransform: "uppercase", color: C.brandInk, fontWeight: 700 }}>{kicker}</span>
    </Reveal>
    <Reveal at={14} style={{ fontSize: 70, fontWeight: 780, letterSpacing: -2, lineHeight: 1.1, marginTop: 26 }}>
      {title}
    </Reveal>
    <div style={{ marginTop: 34, display: "grid", gap: 20 }}>
      {points.map((p, i) => (
        <Reveal key={p} at={36 + i * 22} style={{ display: "flex", gap: 16, fontSize: 32, lineHeight: 1.35, color: C.ink2 }}>
          <svg width="34" height="34" viewBox="0 0 24 24" style={{ flex: "none", marginTop: 5 }}>
            <circle cx="12" cy="12" r="11" fill={C.goodBg} />
            <path d="M7 12.5l3.2 3.2L17 9" fill="none" stroke={C.good} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>{p}</span>
        </Reveal>
      ))}
    </div>
  </div>
);

export const Feature = ({ length, copy, children }: { length: number; copy: ReactNode; children: ReactNode }) => (
  <Scene length={length} bg={C.bg}>
    <AbsoluteFill style={{ flexDirection: "row", alignItems: "center", padding: "0 100px", gap: 80 }}>
      {copy}
      <div style={{ flex: 1, display: "flex", justifyContent: "center" }}>{children}</div>
    </AbsoluteFill>
  </Scene>
);

const Doctor = () => (
  <Feature
    length={D.doctor}
    copy={
      <Copy
        step="1"
        kicker="The doctor decides"
        title={
          <>
            Own view first.
            <br />
            AI second.
          </>
        }
        points={["The AI result stays hidden until the doctor opens it", "The score, the site's threshold and a heatmap of where the AI looked", "Disagreeing needs a reason, and every read is recorded"]}
      />
    }
  >
    {/* 1000px wide: the 3255px-tall page becomes 1695px, so pan to show the AI result. */}
    <Shot src="doctor-read.png" width={1000} height={860} panTo={300} length={D.doctor} />
  </Feature>
);

const Owner = () => (
  <Feature
    length={D.owner}
    copy={
      <Copy
        step="2"
        kicker="Owners and deadlines"
        title={
          <>
            Every step has
            <br />a name and a date.
          </>
        }
        points={["A tracker shows how far each person has got", "Missed deadlines go to a supervisor, then the programme officer", "Lost cases can be reopened where they stopped"]}
      />
    }
  >
    <Shot src="health-worker-case.png" width={1000} height={860} panTo={150} length={D.owner} />
  </Feature>
);

const Phone = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const bubble = spring({ frame: frame - 96, fps, config: { damping: 14, stiffness: 120 } });
  return (
    <Feature
      length={D.phone}
      copy={
        <Copy
          step="3"
          kicker="In the field"
          title={
            <>
              Built for phones.
              <br />
              Safe for patients.
            </>
          }
          points={["Health workers see what is due, soonest first", "Reminders in English and Hindi", "Messages never name the disease, the test or a result"]}
        />
      }
    >
      <div style={{ display: "flex", alignItems: "center", gap: 50 }}>
        <div style={{ borderRadius: 54, padding: 14, background: C.ink, boxShadow: "0 40px 90px rgba(20,26,38,0.3)" }}>
          <div style={{ width: 380, height: 822, borderRadius: 42, overflow: "hidden", background: "#fff" }}>
            <Img src={staticFile("phone-tasks.png")} style={{ width: "100%", display: "block" }} />
          </div>
        </div>
        <div style={{ width: 430, transform: `scale(${bubble})`, transformOrigin: "left center", opacity: bubble }}>
          <div style={{ fontSize: 22, color: C.muted, fontWeight: 600, marginBottom: 10 }}>Text message</div>
          <div style={{ background: "#fff", border: `1px solid ${C.line}`, borderRadius: "26px 26px 26px 6px", padding: "24px 26px", fontSize: 27, lineHeight: 1.45, boxShadow: "0 18px 40px rgba(20,26,38,0.12)" }}>
            Namaste Asha. This is City Health Centre. Please visit Room 4 tomorrow for your follow-up appointment.
          </div>
          <div style={{ marginTop: 16, fontSize: 22, color: C.good, fontWeight: 700 }}>No disease. No test. No result.</div>
        </div>
      </div>
    </Feature>
  );
};

const Dash = () => (
  <Feature
    length={D.dash}
    copy={
      <Copy
        step="4"
        kicker="For the programme"
        title={
          <>
            See where
            <br />
            people drop off.
          </>
        }
        points={["From flagged to treatment started, step by step", "Who is past deadline right now", "Every change in an audit trail"]}
      />
    }
  >
    <Shot src="dashboard.png" width={1040} height={650} length={D.dash} />
  </Feature>
);

const Cal = () => (
  <Feature
    length={D.cal}
    copy={
      <Copy
        step="5"
        kicker="Any AI reader"
        title={
          <>
            Thresholds set
            <br />
            on your own data.
          </>
        }
        points={["Sensitivity and specificity with 95% confidence intervals", "Checked against the WHO targets", "Lower thresholds for people the AI under-detects"]}
      />
    }
  >
    <Shot src="calibration.png" width={1040} height={650} length={D.cal} />
  </Feature>
);

// ---------- 9. Close ----------
const Close = () => {
  const frame = useCurrentFrame();
  const steps = ["Flagged", "Referred", "Sample collected", "Confirmed", "Treatment started"];
  const progress = interpolate(frame, [16, 80], [0, steps.length], { ...clamp, easing: Easing.inOut(Easing.cubic) });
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
                    <div style={{ width: `${Math.max(0, Math.min(1, progress - i + 1)) * 100}%`, height: "100%", background: "#6aabf1" }} />
                  </div>
                )}
                <div style={{ position: "relative", width: 46, height: 46, borderRadius: "50%", margin: "0 auto", background: done ? "#6aabf1" : C.night, border: `3px solid ${done ? "#6aabf1" : "rgba(255,255,255,0.3)"}`, display: "grid", placeItems: "center" }}>
                  {done && (
                    <svg width="24" height="24" viewBox="0 0 24 24">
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
        <Reveal at={66} style={{ fontSize: 58, fontWeight: 700, marginTop: 26, color: "#6aabf1", letterSpacing: -1 }}>
          Nobody lost in between.
        </Reveal>
        <Reveal at={84} style={{ fontSize: 32, color: "#c9d3e3", marginTop: 34 }}>
          Open source · github.com/Dupahar/followthrough
        </Reveal>
        <Reveal at={94} style={{ fontSize: 24, color: "#9aa7bd", marginTop: 26 }}>
          Prototype. Decision support only, not for clinical use. All data shown is synthetic.
        </Reveal>
      </AbsoluteFill>
    </Scene>
  );
};

/** One narration clip per scene, starting just after the scene fades in. */
export const Narration = ({ set, lengths }: { set: string; lengths: number[] }) => {
  let start = 0;
  return (
    <>
      {lengths.map((length, i) => {
        const from = start + 8;
        start += length;
        return (
          <Sequence key={i} from={from} durationInFrames={length - 8}>
            <Audio src={staticFile(`vo/${set}-${String(i).padStart(2, "0")}.wav`)} />
          </Sequence>
        );
      })}
    </>
  );
};

export const Launch = ({ narrated = false }: { narrated?: boolean }) => (
  <AbsoluteFill style={{ background: C.night }}>
    {narrated && <Narration set="launch" lengths={Object.values(D)} />}
    <Series>
      <Series.Sequence durationInFrames={D.hook}><Hook /></Series.Sequence>
      <Series.Sequence durationInFrames={D.problem}><Problem /></Series.Sequence>
      <Series.Sequence durationInFrames={D.brand}><Brand /></Series.Sequence>
      <Series.Sequence durationInFrames={D.doctor}><Doctor /></Series.Sequence>
      <Series.Sequence durationInFrames={D.owner}><Owner /></Series.Sequence>
      <Series.Sequence durationInFrames={D.phone}><Phone /></Series.Sequence>
      <Series.Sequence durationInFrames={D.dash}><Dash /></Series.Sequence>
      <Series.Sequence durationInFrames={D.cal}><Cal /></Series.Sequence>
      <Series.Sequence durationInFrames={D.close}><Close /></Series.Sequence>
    </Series>
  </AbsoluteFill>
);
