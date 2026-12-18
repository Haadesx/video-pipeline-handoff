import React from 'react';
import {Background, Foreground, Glass, Rings, Stack} from './phoneStack';

// Procedural layers, referenced from world.json as {"proc": "<id>"}.
// Real episodes use {"src": "world/<slug>/layer_N.png"} instead.
export const PROC: Record<string, React.FC> = {
  'phone/bg': Background,
  'phone/rings': Rings,
  'phone/stack': Stack,
  'phone/glass': Glass,
  'phone/fg': Foreground,
};
