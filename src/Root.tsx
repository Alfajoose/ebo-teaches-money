import React from 'react';
import {CalculateMetadataFunction, Composition, getStaticFiles, staticFile} from 'remotion';
import {getAudioDurationInSeconds} from '@remotion/media-utils';
import {VendingVideo, VideoProps} from './Video';
import {CastTest} from './cast/CastTest';
import {FaceTest} from './cast/FaceTest';
import {CycleTest} from './cast/CycleTest';
import {PoseSheetOld, PoseSheetCal, PoseSheetGroup} from './cast/PoseSheetComps';
import {EboViewsSheet, EboFacesSheet, EboCalibSheet} from './cast/EboSheets';
import {KonkaShort01, K01_DURATION, K01_W, K01_H} from './series/konka01';
import {CastVideo} from './castep/CastVideo';
import {EboEp01, EP01_DURATION} from './series/ep01';
import {EboEp01Short, EP01_SHORT_DURATION} from './series/ep01short';
import {EboEp02, EP02_DURATION} from './series/ep02';
import {EboEp03, EP03_DURATION, EP03_W, EP03_H} from './series/ep03';
import {Ep03Storyboard, EP03_BOARD_PANELS} from './series/ep03board';
import {Ep04Storyboard, EP04_BOARD_PANELS} from './series/ep04board';
import {EboEp04, EP04_DURATION, EP04_W, EP04_H} from './series/ep04';
import {VW, VH, VFPS} from './series/kit';
import {FPS, HEIGHT, TOTAL_FRAMES, WIDTH} from './timing';
import type {NarrationTiming} from './sync';
import {EboEp06, EP06_DURATION, EP06_W, EP06_H} from './series/ep06';
import {EboEp07, EP07_DURATION, EP07_W, EP07_H} from './series/ep07';
import {EboEp08, EP08_DURATION, EP08_W, EP08_H} from './series/ep08';
import {EboEp09, EP09_DURATION, EP09_W, EP09_H} from './series/ep09';
import {Ep10Board, EP10_BOARD_PANELS} from './series/ep10board';
import {EboEp10, EP10_DURATION, EP10_W, EP10_H} from './series/ep10';
import {Ep10ThreeTest, EP10_3D_DURATION, EP10_3D_W, EP10_3D_H} from './series/ep10three';
import {Ebo3DTest, EBO3D_DURATION} from './series/ebo3dtest';
import {Ep11Board, EP11_BOARD_PANELS} from './series/ep11board';
import {EboEp11, EP11_DURATION, EP11_W, EP11_H} from './series/ep11';
import {Ep12Board, EP12_BOARD_PANELS} from './series/ep12board';
import {EboEp12, EP12_DURATION, EP12_W, EP12_H} from './series/ep12';
import {Ep13CastTest} from './series/ep13cast';
import {Ep13Board, EP13_BOARD_PANELS} from './series/ep13board';
import {EboEp13, EP13_DURATION, EP13_W, EP13_H} from './series/ep13';
import {Ep13RigBoard} from './series/ep13rig';
import {Ep13Props} from './series/ep13props';
import {ViewTest} from './series/viewtest';
import {EgyptSheet} from './series/egyptsheet';
import {Ep13V3Board} from './series/ep13v3';
import {EboEgypt01, EG1_DURATION, EG1_W, EG1_H} from './series/egypt01';
import {EboHandsSheet} from './cast/hands';
import {EboContactSheet} from './cast/ContactSheet';
import {EboEp05, EP05_DURATION, EP05_W, EP05_H} from './series/ep05';
import {Short01ThumbVertical, Short01ThumbWide, Ep05ThumbVertical, Ep05ThumbWide} from './series/thumbs';

const hasPublicFile = async (name: string) => {
  try {
    if (getStaticFiles().some((f) => f.name === name)) return true;
  } catch {
    // getStaticFiles is unavailable in some environments; fall through
  }
  try {
    const res = await fetch(staticFile(name), {method: 'HEAD'});
    return res.ok;
  } catch {
    return false;
  }
};

/**
 * Looks for public/narration.mp3 (+ optional public/narration-timing.json).
 * The video always stays exactly 58 seconds.
 */
const metadataFor = (audio: string, timingFile: string): CalculateMetadataFunction<VideoProps> => async ({props}) => {
  const hasAudio = await hasPublicFile(audio);
  let audioDurationInSeconds: number | null = null;
  let timing: NarrationTiming | null = null;
  if (hasAudio) {
    try {
      audioDurationInSeconds = await getAudioDurationInSeconds(staticFile(audio));
    } catch {
      audioDurationInSeconds = null;
    }
    if (await hasPublicFile(timingFile)) {
      try {
        timing = (await (await fetch(staticFile(timingFile))).json()) as NarrationTiming;
      } catch {
        timing = null;
      }
    }
  }
  return {
    durationInFrames: TOTAL_FRAMES,
    props: {...props, sync: {hasAudio, audioDurationInSeconds, timing}},
  };
};

export const RemotionRoot: React.FC = () => (
  <>
  <Composition
    id="CastTest"
    component={CastTest}
    durationInFrames={60}
    fps={FPS}
    width={WIDTH}
    height={HEIGHT}
    defaultProps={{rows: [0, 1, 2, 3, 4]}}
  />
  <Composition id="EboTeachesMoney-Ep01" component={EboEp01} durationInFrames={EP01_DURATION} fps={VFPS} width={VW} height={VH} defaultProps={{layer: 'full' as const}} />
  <Composition id="EboTeachesMoney-Ep02" component={EboEp02} durationInFrames={EP02_DURATION} fps={VFPS} width={VW} height={VH} defaultProps={{layer: 'full' as const}} />
  <Composition id="EboTeachesMoney-Ep03" component={EboEp03} durationInFrames={EP03_DURATION} fps={VFPS} width={EP03_W} height={EP03_H} defaultProps={{layer: 'full' as const}} />
  <Composition id="EboTeachesMoney-Ep04" component={EboEp04} durationInFrames={EP04_DURATION} fps={VFPS} width={EP04_W} height={EP04_H} defaultProps={{layer: 'full' as const}} />
  <Composition id="Ep04-Storyboard" component={Ep04Storyboard} durationInFrames={EP04_BOARD_PANELS} fps={1} width={1920} height={1080} />
  <Composition id="Ep03-Storyboard" component={Ep03Storyboard} durationInFrames={EP03_BOARD_PANELS} fps={1} width={1920} height={1080} />
  <Composition id="EboTeachesMoney-Ep01-Short" component={EboEp01Short} durationInFrames={EP01_SHORT_DURATION} fps={VFPS} width={VW} height={VH} defaultProps={{layer: 'full' as const}} />
  {(['stand', 'talk', 'emotion', 'sit', 'lie', 'action', 'hands', 'front', 'back'] as const).map((g) => (
    <Composition key={g} id={`PoseSheet-${g}`} component={PoseSheetGroup} durationInFrames={1} fps={30} width={1920} height={1080} defaultProps={{group: g, who: 'ebo' as const}} />
  ))}
  <Composition id="Konka-Short01" component={KonkaShort01} durationInFrames={K01_DURATION} fps={30} width={K01_W} height={K01_H} defaultProps={{layer: 'full' as const}} />
  <Composition id="Ebo-Calib" component={EboCalibSheet} durationInFrames={1} fps={30} width={1920} height={1080} />
  <Composition id="EboTeachesMoney-Ep06" component={EboEp06} durationInFrames={EP06_DURATION} fps={30} width={EP06_W} height={EP06_H} />
  <Composition id="EboTeachesMoney-Ep07" component={EboEp07} durationInFrames={EP07_DURATION} fps={30} width={EP07_W} height={EP07_H} />
  <Composition id="EboTeachesMoney-Ep08" component={EboEp08} durationInFrames={EP08_DURATION} fps={30} width={EP08_W} height={EP08_H} />
  <Composition id="EboTeachesMoney-Ep09" component={EboEp09} durationInFrames={EP09_DURATION} fps={30} width={EP09_W} height={EP09_H} />
  <Composition id="Ep10-Board" component={Ep10Board} durationInFrames={EP10_BOARD_PANELS} fps={30} width={1080} height={1920} />
  <Composition id="EboTeachesMoney-Ep10" component={EboEp10} durationInFrames={EP10_DURATION} fps={30} width={EP10_W} height={EP10_H} />
  <Composition id="Ep10-3D-Test" component={Ep10ThreeTest} durationInFrames={EP10_3D_DURATION} fps={30} width={EP10_3D_W} height={EP10_3D_H} />
  <Composition id="Ebo-3D-Test" component={Ebo3DTest} durationInFrames={EBO3D_DURATION} fps={30} width={1080} height={1920} />
  <Composition id="Ep11-Board" component={Ep11Board} durationInFrames={EP11_BOARD_PANELS} fps={30} width={1080} height={1920} />
  <Composition id="EboTeachesMoney-Ep11" component={EboEp11} durationInFrames={EP11_DURATION} fps={30} width={EP11_W} height={EP11_H} />
  <Composition id="Ep12-Board" component={Ep12Board} durationInFrames={EP12_BOARD_PANELS} fps={30} width={1080} height={1920} />
  <Composition id="EboTeachesMoney-Egypt01" component={EboEgypt01} durationInFrames={EG1_DURATION} fps={30} width={EG1_W} height={EG1_H} />
  <Composition id="EboTeachesMoney-Ep13" component={EboEp13} durationInFrames={EP13_DURATION} fps={30} width={EP13_W} height={EP13_H} />
  <Composition id="Ep13-V3Board" component={Ep13V3Board} durationInFrames={46} fps={30} width={1080} height={1920} />
  <Composition id="EgyptSheet" component={EgyptSheet} durationInFrames={5} fps={30} width={1080} height={1920} />
  <Composition id="ViewTest" component={ViewTest} durationInFrames={9} fps={30} width={1920} height={1080} />
  <Composition id="Ep13-Props" component={Ep13Props} durationInFrames={10} fps={30} width={1080} height={1920} />
  <Composition id="Ep13-RigBoard" component={Ep13RigBoard} durationInFrames={44} fps={30} width={1080} height={1920} />
  <Composition id="Ep13-Board" component={Ep13Board} durationInFrames={EP13_BOARD_PANELS} fps={30} width={1080} height={1920} />
  <Composition id="Ep13-CastTest" component={Ep13CastTest} durationInFrames={1} fps={30} width={1080} height={1920} />
  <Composition id="EboTeachesMoney-Ep12" component={EboEp12} durationInFrames={EP12_DURATION} fps={30} width={EP12_W} height={EP12_H} />
  <Composition id="Ebo-Hands" component={EboHandsSheet} durationInFrames={1} fps={30} width={1080} height={1920} />
  <Composition id="Ebo-ContactPoses" component={EboContactSheet} durationInFrames={1} fps={30} width={1080} height={1920} />
  <Composition id="EboTeachesMoney-Ep05" component={EboEp05} durationInFrames={EP05_DURATION} fps={30} width={EP05_W} height={EP05_H} />
  <Composition id="Short01-Thumb" component={Short01ThumbVertical} durationInFrames={1} fps={30} width={1080} height={1920} />
  <Composition id="Short01-Thumb-16x9" component={Short01ThumbWide} durationInFrames={1} fps={30} width={1280} height={720} />
  <Composition id="Ep05-Thumb" component={Ep05ThumbVertical} durationInFrames={1} fps={30} width={1080} height={1920} />
  <Composition id="Ep05-Thumb-16x9" component={Ep05ThumbWide} durationInFrames={1} fps={30} width={1280} height={720} />
  <Composition id="Ebo-Views" component={EboViewsSheet} durationInFrames={1} fps={30} width={1920} height={1080} />
  <Composition id="Ebo-Eyes" component={EboFacesSheet} durationInFrames={1} fps={30} width={1920} height={1080} defaultProps={{part: 'eyes' as const}} />
  <Composition id="Ebo-Mouths" component={EboFacesSheet} durationInFrames={1} fps={30} width={1920} height={1080} defaultProps={{part: 'mouths' as const}} />
  <Composition id="PoseSheet-Cal" component={PoseSheetCal} durationInFrames={1} fps={30} width={1920} height={1080} />
  <Composition id="PoseSheet-Old" component={PoseSheetOld} durationInFrames={1} fps={30} width={1920} height={1080} defaultProps={{}} />
  <Composition id="CycleTest" component={CycleTest} durationInFrames={60} fps={VFPS} width={WIDTH} height={HEIGHT} defaultProps={{}} />
  <Composition id="FaceTest" component={FaceTest} durationInFrames={1} fps={FPS} width={WIDTH} height={HEIGHT} />
  <Composition
    id="VendingMachineMoney"
    component={VendingVideo}
    durationInFrames={TOTAL_FRAMES}
    fps={FPS}
    width={WIDTH}
    height={HEIGHT}
    defaultProps={{showCaptions: true, sync: {hasAudio: false, audioDurationInSeconds: null, timing: null}}}
    calculateMetadata={metadataFor('narration.mp3', 'narration-timing.json')}
  />
  <Composition
    id="VendingMachineMoneyCast"
    component={CastVideo}
    durationInFrames={TOTAL_FRAMES}
    fps={FPS}
    width={WIDTH}
    height={HEIGHT}
    defaultProps={{showCaptions: true, sync: {hasAudio: false, audioDurationInSeconds: null, timing: null}}}
    calculateMetadata={metadataFor('narration-ebo.mp3', 'narration-ebo-timing.json')}
  />
  </>
);
