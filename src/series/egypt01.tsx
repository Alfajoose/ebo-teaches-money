import React from 'react';
import {AbsoluteFill, Html5Audio, staticFile, useCurrentFrame} from 'remotion';
import {NoScaleContext} from '../noScale';
import {HandDrawnContext} from '../handDrawn';
import {StageSizeContext} from './exportCtx';
import {VFPS, Word, VStage, lipFrame} from './kit';
import {useMarkerFont} from './filterKit';
import {DoodleAnim} from '../components/StickFigures';
import {Ep13Anim} from './ep13board';
import {RigCharacter} from '../cast/RigCharacter';
import {CastId} from '../cast/castConfig';
import {Pose, POSES} from '../components/Character';
import {POSE, CONTACT, frontOn, gentle} from '../cast/poses';
import {OfficeDesk, OfficeSet, Papers} from '../components/SorryProps';
import {ChamberSet, Crook, headCloth, DrawnCurtain, FLOOR, GodRays, Jug, NileVillageSet, OUTFIT, Platter, Reed, RoyalCouch, Throne, ThroneRoomSet} from '../components/EgyptProps';
import wordsJson from './data/egypt01-words.json';
import envJson from './data/egypt01-env.json';

/**
 * Egypt short, "The Pharaoh's Anal Guardian" (vertical, ~56 s). Ebo narrates from his office (hook and outro, to
 * camera); the story is acted in ancient Egypt: the boss rig as the Pharaoh, Etoo as the royal physician (the
 * Guardian), Mica and Christy as villagers (Konka's eye frames await the user's fix), all in costume (EgyptProps OUTFIT via RigCharacter `dress`).
 * The procedure stays off-screen (curtains, the steaming jug, faces). No text on screen, fixed camera, no wobble.
 */
export const EG1_W = 1080;
export const EG1_H = 1920;
const WORDS = wordsJson as (Word & {who: string})[];
const ENV = envJson as Record<string, number[]>;
const END = WORDS[WORDS.length - 1].e + 1.0;
export const EG1_DURATION = Math.ceil(END * VFPS);
const clean = (s: string) => s.toLowerCase().replace(/[^a-z']/g, '');
/** The start of the n-th (1-based) word that reads `w`, a touch early so the cut leads the word. */
const at = (w: string, n = 1) => {
  let k = 0;
  for (const x of WORDS) if (clean(x.w) === w && ++k === n) return Math.max(0, x.s - 0.06);
  throw new Error(`no word ${w} #${n}`);
};

type Look = Partial<Pose>;
type Dress = React.ComponentProps<typeof RigCharacter>['dress'];
const DRESS: Partial<Record<CastId, Dress>> = {boss: OUTFIT.pharaoh, etoo: OUTFIT.physician, mica: OUTFIT.villager, konka: OUTFIT.villagerB, christy: {...OUTFIT.villagerB, head: headCloth('#D9C8A0')}};
const R: React.FC<{who: CastId; x: number; y?: number; s?: number; p?: Look; facing?: 1 | -1; hold?: React.ReactNode; talk?: boolean; touch?: keyof typeof CONTACT; cycle?: 'fastWalk' | 'walk'; turn?: 'side' | 'back'}> = ({who, x, y = FLOOR, s = 1.2, p = {}, facing = 1, hold, talk, touch, cycle, turn}) => {
  const {f, speaker, mouth} = React.useContext(Ep13Anim);
  const front = who === 'ebo' || who === 'etoo';
  let pose = {...(front ? POSE.stand : (POSES.standing as Pose)), ...p} as Pose;
  if (touch) pose = {...pose, ...CONTACT[touch], ...p, contact: true, view: 1} as Pose;
  const lip = talk && speaker === 'ebo' && who === 'ebo' ? mouth : undefined;
  const final = turn ? gentle({...pose, view: turn === 'back' ? 3 : 0} as Pose) : front && !touch && !cycle ? gentle(frontOn(pose)) : gentle(pose);
  return (
    <RigCharacter who={who} x={x} y={y} scale={s} facing={facing} t={f} noBlink={f === 0} mouthFrame={lip} cycle={cycle} pose={final} dress={DRESS[who]}>
      {hold}
    </RigCharacter>
  );
};
/** Head-and-shoulders over a set. */
const Close: React.FC<Omit<React.ComponentProps<typeof R>, 'x'> & {x?: number}> = ({x = 540, ...props}) => <R x={x} y={1980} s={2.6} {...props} />;
/** A closer framing of the same place (a still framing, not a camera move). */
const Zoom: React.FC<{k: number; cx?: number; cy?: number; children: React.ReactNode}> = ({k, cx = 540, cy = 1100, children}) => <g transform={`translate(${cx} ${cy}) scale(${k}) translate(${-cx} ${-cy})`}>{children}</g>;
const walk = (l: number, from: number, to: number, dur = 1.6) => from + (to - from) * Math.min(1, l / dur);
/** Stepping legs for rigs without a walk cycle (Etoo, Konka): alternate every 0.2 s while moving. */
const steps = (l: number, dur: number): Look => (l < dur ? (Math.floor(l * 5) % 2 ? {legL: [-18, 0], legR: [4, 0]} : {legL: [4, 0], legR: [-18, 0]}) : {});
const ease = (l: number, a: number, d: number) => Math.min(1, Math.max(0, (l - a) / d));

const CROOK = <g transform="scale(0.8)"><Crook /></g>;
const REED = <g transform="scale(0.9)"><Reed /></g>;
const LONG_REED = <g transform="scale(1.5)"><Reed long /></g>;
const PLATE = <g transform="scale(0.5)"><Platter /></g>;
const PROUD: Look = {...POSE.happy, eyes: 'happy', mouth: 'smile'};
const STRAIN: Look = {eyes: 'squint', mouth: 'wobbly', sweat: 1, brows: 'sad', tilt: 6};

/** The office (Ebo, to camera): Ebo behind his own desk. */
const Office: React.FC<{p: Look; talk?: boolean; close?: boolean}> = ({p, talk = true, close}) =>
  close ? <g><OfficeSet /><Close who="ebo" p={p} talk={talk} /></g> : <g><OfficeSet /><R who="ebo" x={540} y={FLOOR + 40} s={1.7} p={p} talk={talk} /><OfficeDesk x={540} /></g>;
/** The throne room, the Pharaoh at his throne. */
const Throne1: React.FC<{p?: Look; hold?: React.ReactNode; rays?: boolean; children?: React.ReactNode}> = ({p = {eyes: 'half', mouth: 'smirk'}, hold = CROOK, rays, children}) => (
  <g><ThroneRoomSet />{rays && <GodRays x={540} y={820} />}<Throne x={540} /><R who="boss" x={540} y={FLOOR - 80} p={p} hold={hold} />{children}</g>
);

type Shot = {at: number; sec: string; draw: (l: number) => React.ReactNode};
const SHOTS: Shot[] = [
  // ── hook ──
  {at: 0, sec: 'Hook', draw: () => <Office p={{...POSE.sad, eyes: 'half', mouth: 'flat', brows: 'up'}} />},
  {at: at('in'), sec: 'Hook', draw: (l) => <g><NileVillageSet /><R who="mica" x={walk(l, -100, 300, 1.2)} s={0.8} facing={1} cycle="fastWalk" /></g>},
  {at: at('one'), sec: 'Hook', draw: () => <Throne1><R who="etoo" turn="side" facing={-1} x={900} p={PROUD} hold={REED} /></Throne1>},
  {at: at('the', 1), sec: 'Hook', draw: () => <g><ThroneRoomSet /><Close who="etoo" p={{...POSE.nervous, eyes: 'happy', mouth: 'grin'}} /></g>},
  {at: at('anal'), sec: 'Hook', draw: () => <Office close p={{eyes: 'wide', mouth: 'o', brows: 'up', sweat: 1}} />},
  // ── setup ──
  {at: at('officially'), sec: 'Setup', draw: () => <Throne1><R who="etoo" turn="side" facing={-1} x={880} p={{...POSE.presentTaDa, eyes: 'happy', mouth: 'smile'}} /></Throne1>},
  {at: at('unofficially'), sec: 'Setup', draw: () => <Throne1 hold={PLATE} p={{eyes: 'happy', mouth: 'smile'}}><R who="etoo" turn="side" facing={-1} x={920} s={1.0} touch="armsCrossed" p={{eyes: 'half', mouth: 'flat'}} /><g transform={`translate(1000 ${FLOOR})`}><Jug /></g></Throne1>},
  {at: at('whenever'), sec: 'Setup', draw: (l) => <g><ThroneRoomSet /><Close who="boss" p={{eyes: Math.floor(l * 4) % 2 ? 'closed' : 'happy', mouth: Math.floor(l * 6) % 2 ? 'o' : 'grin'}} hold={PLATE} /></g>},
  {at: at('and', 1), sec: 'Setup', draw: () => <g><ThroneRoomSet /><Close who="boss" p={STRAIN} /></g>},
  {at: at('let'), sec: 'Setup', draw: () => <g><ThroneRoomSet /><Close who="etoo" turn="side" facing={-1} p={{eyes: 'half', mouth: 'smirk', brows: 'up'}} /></g>},
  // ── the procedure ──
  {at: at('instead', 1), sec: 'Procedure', draw: () => <g><ChamberSet /><Close who="etoo" p={{...POSE.stopHand, eyes: 'half', mouth: 'flat'}} /></g>},
  {at: at('this', 1), sec: 'Procedure', draw: (l) => <g><ChamberSet /><R who="etoo" x={540} s={1.3} p={{...PROUD, armR: [walk(l, 10, 150, 0.5), 10]}} hold={REED} /><g transform={`translate(260 ${FLOOR})`}><Jug /></g></g>},
  {at: at('a', 3), sec: 'Procedure', draw: () => <g><ChamberSet /><Zoom k={2.1} cx={800} cy={900}><R who="etoo" x={540} s={1.3} p={{...PROUD, armR: [150, 10]}} hold={REED} /></Zoom></g>},
  {at: at('when'), sec: 'Procedure', draw: () => <g><ChamberSet /><RoyalCouch x={640} /><R who="boss" x={640} y={FLOOR - 140} s={1.0} turn="side" facing={-1} p={STRAIN} /></g>},
  {at: at('the', 5), sec: 'Procedure', draw: (l) => <g><ChamberSet /><RoyalCouch x={640} /><R who="boss" x={640} y={FLOOR - 140} s={1.0} turn="side" facing={-1} p={STRAIN} /><R who="etoo" turn="side" facing={1} x={walk(l, -120, 260, 1.1)} p={{...PROUD, ...steps(l, 1.1)}} hold={REED} /></g>},
  {at: at('insert'), sec: 'Procedure', draw: (l) => <g><ChamberSet /><RoyalCouch x={640} /><R who="boss" x={640} y={FLOOR - 140} s={1.0} turn="side" facing={-1} p={STRAIN} /><R who="etoo" turn="side" facing={1} x={330} p={PROUD} hold={REED} /><DrawnCurtain c={ease(l, 0, 0.5)} /></g>},
  {at: at('and', 2), sec: 'Procedure', draw: () => <g><ChamberSet /><Close who="etoo" turn="side" facing={1} p={{eyes: 'closed', mouth: 'o', brows: 'up'}} /><g transform={`translate(900 ${FLOOR + 280}) scale(1.6)`}><Jug /></g></g>},
  {at: at('straight'), sec: 'Procedure', draw: (l) => <g><ChamberSet /><Close who="boss" turn="side" facing={-1} p={{eyes: 'wide', mouth: 'o', sweat: 1, brows: 'up', lift: -60 * ease(l, 0, 0.15)}} /></g>},
  {at: at('to'), sec: 'Procedure', draw: () => <g><ChamberSet /><Close who="boss" p={{eyes: 'closed', mouth: 'smile', brows: 'up'}} /></g>},
  // ── the twist ──
  {at: at('sounds'), sec: 'Twist', draw: () => <Office p={{eyes: 'squint', mouth: 'grin', sweat: 1, brows: 'sad'}} />},
  {at: at('wrong'), sec: 'Twist', draw: () => <Office close p={{...POSE.point, eyes: 'squint', mouth: 'flat', brows: 'angry'}} />},
  {at: at('in', 2), sec: 'Twist', draw: () => <g><ThroneRoomSet /><R who="mica" turn="side" facing={1} x={180} s={1.0} p={{eyes: 'wide', mouth: 'o'}} /><R who="christy" facing={-1} x={900} s={1.0} p={{eyes: 'happy', mouth: 'smile'}} /><R who="etoo" x={540} s={1.3} p={{...POSE.cheer, eyes: 'happy', mouth: 'grin'}} hold={REED} /></g>},
  {at: at('because'), sec: 'Twist', draw: () => <Throne1 rays p={{eyes: 'closed', mouth: 'smile', brows: 'up', tilt: -6}} />},
  {at: at('tending'), sec: 'Twist', draw: () => <g><ThroneRoomSet /><Close who="etoo" p={{eyes: 'closed', mouth: 'smirk', brows: 'up', tilt: -8}} hold={REED} /></g>},
  // ── the lower classes ──
  {at: at('and', 3), sec: 'Lower Classes', draw: (l) => <g><NileVillageSet /><R who="mica" x={walk(l, 120, 400, 1.4)} facing={1} cycle="fastWalk" /><R who="christy" x={walk(l, 980, 760, 1.4)} facing={-1} p={{eyes: 'happy', mouth: 'smile', ...steps(l, 1.4)}} /></g>},
  {at: at('regular'), sec: 'Lower Classes', draw: () => <g><NileVillageSet /><R who="mica" turn="side" facing={1} x={330} p={{...POSE.shrug, mouth: 'smile'}} /><R who="christy" facing={-1} x={760} p={{eyes: 'open', mouth: 'flat'}} hold={LONG_REED} /></g>},
  {at: at('they'), sec: 'Lower Classes', draw: (l) => <g><NileVillageSet /><R who="mica" turn="side" facing={1} x={540} y={FLOOR - 20} p={{eyes: 'happy', mouth: 'grin', armR: [walk(l, 20, 140, 0.4), 10]}} hold={LONG_REED} /></g>},
  {at: at('and', 4), sec: 'Lower Classes', draw: () => <g><NileVillageSet /><R who="christy" facing={-1} x={760} p={{eyes: 'wide', mouth: 'o', sweat: 1, brows: 'up'}} /></g>},
  // ── the outro ──
  {at: at('so'), sec: 'Outro', draw: () => <Office p={{...POSE.sad, eyes: 'half', mouth: 'flat'}} />},
  {at: at('just', 3), sec: 'Outro', draw: () => <Office close p={{...POSE.explain, eyes: 'happy', mouth: 'smile'}} />},
  {at: at('shepherd'), sec: 'Outro', draw: () => <g><ThroneRoomSet /><Close who="etoo" p={{...POSE.cheer, eyes: 'happy', mouth: 'grin'}} hold={REED} /></g>},
];

const START = SHOTS.map((s) => s.at);
export const EG1_SHOT_TIMES = START;
export const EG1_SECTIONS = SHOTS.map((s, i) => `${String(i + 1).padStart(2, '0')} ${s.sec}`);
export const eg1ShotAt = (f: number) => {
  const t = f / VFPS;
  let i = 0;
  for (let k = 0; k < START.length; k++) if (t >= START[k]) i = k;
  return i;
};

// ───────────────────────── sound ─────────────────────────
export const EG1_SFX = () => [
  {at: START[4] + 0.1, sfx: 'pop', vol: 0.6}, // "anal guardian": Ebo's face
  {at: START[7] + 0.1, sfx: 'crunch', vol: 0.4}, {at: START[7] + 0.6, sfx: 'crunch', vol: 0.4}, // the pharaoh eats
  {at: START[11] + 0.2, sfx: 'whoosh', vol: 0.4}, // the reed held up
  ...[0, 0.35, 0.7].map((d) => ({at: START[14] + d, sfx: 'footstep', vol: 0.45})), // he steps up
  {at: START[15], sfx: 'slide', vol: 0.6}, // the curtains close
  {at: START[16] + 0.15, sfx: 'whoosh', vol: 0.6}, // he blows
  {at: START[17] + 0.05, sfx: 'body_thud', vol: 0.6}, // the pharaoh jolts
  {at: START[18] + 0.15, sfx: 'pop', vol: 0.8}, // the jam clears
  {at: START[20] + 0.1, sfx: 'stamp', vol: 0.7}, // "Wrong."
  {at: START[22] + 0.15, sfx: 'cha_ching', vol: 0.35}, // a living god
  ...[0, 0.35, 0.7, 1.05].map((d) => ({at: START[24] + d, sfx: 'footstep', vol: 0.4})), // villagers walking
  {at: START[26] + 0.15, sfx: 'brush', vol: 0.6}, // a reed pulled from the bank
  {at: START[27] + 0.3, sfx: 'cricket', vol: 0.6}, // the neighbour stares
  ...START.slice(1).map((s) => ({at: s, sfx: 'swoosh', vol: 0.16})), // a soft swoosh on every cut
];
export const EG1_SLAMS: number[] = [];

// ───────────────────────── the frame ─────────────────────────
export const Egypt01Frame: React.FC<{f: number}> = ({f}) => {
  useMarkerFont();
  const t = f / VFPS;
  const i = eg1ShotAt(f);
  const local = Math.max(0, t - START[i]);
  const speaker = Object.keys(ENV).find((k) => (ENV[k][f] ?? 0) > 0.1);
  const mouth = speaker ? lipFrame(ENV[speaker], WORDS, f) : undefined;
  return (
    <StageSizeContext.Provider value={{w: EG1_W, h: EG1_H}}>
      <NoScaleContext.Provider value>
        <HandDrawnContext.Provider value={false}>
          <AbsoluteFill style={{background: '#FFFDF6'}}>
            <VStage framing={{zoom: 1, cx: 540, cy: 960}} bg="#FFFDF6" plain>
              <DoodleAnim.Provider value={{l: local, f}}>
                <Ep13Anim.Provider value={{f: f + 1, l: local, speaker, mouth}}>{SHOTS[i].draw(local)}</Ep13Anim.Provider>
              </DoodleAnim.Provider>
            </VStage>
          </AbsoluteFill>
        </HandDrawnContext.Provider>
      </NoScaleContext.Provider>
    </StageSizeContext.Provider>
  );
};

export const EboEgypt01: React.FC = () => (
  <>
    <Egypt01Frame f={useCurrentFrame()} />
    <Html5Audio src={staticFile('ebo-egypt01/voice.mp3')} />
    <Html5Audio src={staticFile('ebo-egypt01/sfx.mp3')} />
  </>
);
