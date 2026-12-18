import { Composition } from "remotion";
import { TouchHero } from "./TouchHero";

/**
 * The pilot shot: 5.0 s = 150 frames @ 30 fps, 1080x1920 vertical.
 * A fingertip presses a glass slab; the electrode grid under the glass
 * lights up in a wave, charge blooms and shifts, ripples expand, the
 * camera dollies in, a caption line lands at the bottom.
 */
export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="TouchHero"
      component={TouchHero}
      durationInFrames={150}
      fps={30}
      width={1080}
      height={1920}
    />
  );
};
