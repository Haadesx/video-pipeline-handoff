// Material presets. Every call returns a NEW material, because section cuts
// give each part its own clipping planes. All lit materials pick up the scene's
// PMREM environment (RoomEnvironment), so metals reflect something.
import * as THREE from 'three';
import type {MaterialName} from './types';
import {brushedTex, planksTex} from './textures';

export const DEFAULT_COLOR: Record<MaterialName, string> = {
  painted_metal: '#c3c8cf',
  brushed_steel: '#c9cdd3',
  chrome: '#eef0f2',
  copper: '#d0773f',
  brass: '#cfa448',
  white_plastic: '#f1f1ec',
  black_plastic: '#222427',
  rubber: '#1b1c1e',
  glass: '#dcefff',
  frost: '#eef8ff',
  wood: '#a06a3e',
  enamel: '#f5f5f2',
  food: '#c8352b',
  glow_hot: '#ff8a2a',
  glow_cold: '#43d4ff',
  glow_white: '#fff3d6',
};

export const isGlow = (m: MaterialName) => m.startsWith('glow_');

export const makeMaterial = (name: MaterialName, color?: string): THREE.MeshStandardMaterial => {
  const c = new THREE.Color(color ?? DEFAULT_COLOR[name]);
  switch (name) {
    case 'enamel':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.2, metalness: 0.05});
    case 'white_plastic':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.38, metalness: 0});
    case 'black_plastic':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.45, metalness: 0});
    case 'painted_metal':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.4, metalness: 0.35});
    case 'brushed_steel':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.38, metalness: 1, roughnessMap: brushedTex()});
    case 'chrome':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.08, metalness: 1});
    case 'copper':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.28, metalness: 1});
    case 'brass':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.3, metalness: 1});
    case 'rubber':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.92, metalness: 0});
    case 'wood': {
      const m = new THREE.MeshStandardMaterial({color: c, roughness: 0.72, metalness: 0, map: planksTex('light')});
      m.color.multiplyScalar(1.6); // the plank texture carries the tone
      return m;
    }
    case 'food':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.42, metalness: 0});
    case 'glass': {
      const m = new THREE.MeshStandardMaterial({color: c, roughness: 0.05, metalness: 0.1, transparent: true, opacity: 0.28, envMapIntensity: 2.2});
      m.depthWrite = false;
      return m;
    }
    case 'frost':
      return new THREE.MeshStandardMaterial({color: c, roughness: 0.75, metalness: 0, emissive: new THREE.Color('#9fd8ff'), emissiveIntensity: 0.12});
    case 'glow_hot':
    case 'glow_cold':
    case 'glow_white': {
      const m = new THREE.MeshStandardMaterial({color: c, emissive: c.clone(), emissiveIntensity: name === 'glow_white' ? 3 : 2.2, roughness: 0.4, toneMapped: false});
      m.userData.glow = true;
      return m;
    }
    default:
      return new THREE.MeshStandardMaterial({color: c});
  }
};
