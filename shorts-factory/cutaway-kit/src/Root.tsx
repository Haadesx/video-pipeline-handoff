import React from 'react';
import {Composition} from 'remotion';
import {WorldScene, worldFrames, type WorldSceneProps} from './kit/WorldScene';
import type {World} from './world/types';
import proof from './data/world-touch-v2.json';
import pilot from './data/world-touch-pilot.json';

// One composition per world.json. world-touch-v2: the 7-shot proof over the
// procedural set. world-touch-pilot: the owner's WorldFilm pilot converted by
// tools/worldfilm_to_world.py, rendered through the kit on its Krea2 layers.
const WORLDS: [string, World][] = [
  ['WorldScene', proof as unknown as World],
  ['WorldPilotViaKit', pilot as unknown as World],
];

// --props='{"world": {...}}' (or a props file) renders any world.json; length follows the world
const meta = ({props}: {props: WorldSceneProps}) => ({durationInFrames: worldFrames(props.world), fps: props.world.fps ?? 30});

export const RemotionRoot: React.FC = () => (
  <>
    {WORLDS.map(([id, w]) => (
      <React.Fragment key={id}>
        <Composition id={id} component={WorldScene} durationInFrames={worldFrames(w)} fps={w.fps ?? 30} width={1080} height={1920} defaultProps={{world: w, debug: false}} calculateMetadata={meta} />
        <Composition id={`${id}Debug`} component={WorldScene} durationInFrames={worldFrames(w)} fps={w.fps ?? 30} width={1080} height={1920} defaultProps={{world: w, debug: true}} />
      </React.Fragment>
    ))}
  </>
);
