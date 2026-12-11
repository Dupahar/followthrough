import { Composition } from "remotion";
import { Demo, DEMO_FRAMES } from "./Demo";
import { Launch, TOTAL_FRAMES } from "./Launch";

const size = { fps: 30, width: 1920, height: 1080 };

export const Root = () => (
  <>
    <Composition id="Launch" component={Launch} durationInFrames={TOTAL_FRAMES} {...size} defaultProps={{ narrated: false }} />
    <Composition id="LaunchNarrated" component={Launch} durationInFrames={TOTAL_FRAMES} {...size} defaultProps={{ narrated: true }} />
    <Composition id="Demo" component={Demo} durationInFrames={DEMO_FRAMES} {...size} defaultProps={{ narrated: false }} />
    <Composition id="DemoNarrated" component={Demo} durationInFrames={DEMO_FRAMES} {...size} defaultProps={{ narrated: true }} />
  </>
);
