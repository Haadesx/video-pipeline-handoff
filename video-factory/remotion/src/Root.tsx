import { Composition, type CalculateMetadataFunction } from "remotion";
import { Episode } from "./Episode";
import { DEFAULT_PROPS, type EpisodeProps } from "./types";

/**
 * The renderer passes `--width/--height/--fps` on the CLI; duration always
 * comes from `timings.total_frames`, so the composition cannot drift from the
 * audio timeline that produced it.
 */
export const calculateEpisodeMetadata: CalculateMetadataFunction<EpisodeProps> = ({ props }) => {
  const fps = Math.round(Number(props?.timings?.fps ?? 30));
  const total = Math.round(Number(props?.timings?.total_frames ?? 0));

  if (!Number.isFinite(fps) || fps <= 0) {
    throw new Error(`Episode props: timings.fps must be a positive number, got ${String(props?.timings?.fps)}`);
  }
  if (!Number.isFinite(total) || total <= 0) {
    throw new Error(
      `Episode props: timings.total_frames must be a positive number, got ${String(props?.timings?.total_frames)}`,
    );
  }

  return { durationInFrames: total, fps };
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="Episode"
      component={Episode}
      durationInFrames={90}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={DEFAULT_PROPS}
      calculateMetadata={calculateEpisodeMetadata}
    />
  );
};
