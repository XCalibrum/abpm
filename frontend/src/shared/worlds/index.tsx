// SPDX-License-Identifier: LicenseRef-ABPM
import type { ComponentType } from "react";
import { AntarcticScene } from "../Antarctic";
import { Camel } from "../Camel";
import { EgyptScene } from "../Egypt";
import { usePhoto, type CritterLook } from "../look";
import { Penguin, type PenguinProps } from "../Penguin";
import { PhotoBackdrop, PhotoFigure } from "../photo";
import { Mascot } from "./Mascot";
import type { WorldId } from "./mascots";
import { RoomScene, YardScene } from "./petScenes";
import { DungeonScene, ForestScene, SpaceScene, VolcanoScene, type SceneProps } from "./scenes";
import { ChristmasScene } from "./xmasScene";

/**
 * Style z postacią w jednym miejscu: kto jest agentem, jakie ma tło i na czym stoi w Zatoce. Nowy styl tego typu to
 * wpis tutaj i w `modules/live/scene/worlds.ts` (rysunek na canvasie).
 */
export interface Critter {
  Character: ComponentType<PenguinProps>;
  Scene: ComponentType<SceneProps>;
  /** kolor błysku przy ataku w liście agentów */
  strike: string;
  /** podstawka postaci w Zatoce */
  ledge: string;
  /** kolor ramy sceny (widoczny, zanim canvas się narysuje) */
  frame: string;
  /** tło ciemne także w jasnym motywie: napisy na nim muszą być jasne */
  night?: boolean;
  /** tło jasne także w ciemnym motywie: napisy na nim muszą być ciemne */
  day?: boolean;
}

const mascot = (world: WorldId): ComponentType<PenguinProps> => {
  const Character = (props: PenguinProps) => <Mascot world={world} {...props} />;
  return Character;
};

const DRAWN: Record<CritterLook, Critter> = {
  penguins: { Character: Penguin, Scene: AntarcticScene, strike: "#dff1ff", ledge: "inset-x-[-8%] h-[16%] rounded-[50%] bg-[#dceefb] shadow-[0_6px_0_#8fb4d6]", frame: "bg-[#0a1b36]" },
  egypt: { Character: Camel, Scene: EgyptScene, strike: "#e0b04a", ledge: "inset-x-[2%] h-[12%] rounded-sm bg-[#d9b477] shadow-[0_6px_0_#96693a]", frame: "bg-[#3d2a18]" },
  volcano: { Character: mascot("volcano"), Scene: VolcanoScene, strike: "#ff8a2a", ledge: "inset-x-[-2%] h-[13%] rounded-[45%] bg-[#4a2f30] shadow-[0_6px_0_#ff6a1f]", frame: "bg-[#2a1520]", night: true },
  space: { Character: mascot("space"), Scene: SpaceScene, strike: "#4ff0ff", ledge: "inset-x-[4%] h-[8%] rounded-full bg-[#8795ac] shadow-[0_5px_0_#4a5472]", frame: "bg-[#0a0d22]", night: true },
  dungeon: { Character: mascot("dungeon"), Scene: DungeonScene, strike: "#ffc53d", ledge: "inset-x-[0%] h-[13%] rounded-md bg-[#6b5c66] shadow-[0_6px_0_#3d313a]", frame: "bg-[#1c1620]", night: true },
  elves: { Character: mascot("elves"), Scene: ForestScene, strike: "#e8ff9a", ledge: "inset-x-[2%] h-[13%] rounded-[40%] bg-[#a8743c] shadow-[0_6px_0_#6a4528]", frame: "bg-[#1d3d30]", night: true },
  cats: { Character: mascot("cats"), Scene: RoomScene, strike: "#ffb3d1", ledge: "inset-x-[-2%] h-[13%] rounded-[45%] bg-[#b5473a] shadow-[0_6px_0_#f3d9a0]", frame: "bg-[#3a2436]", night: true },
  dogs: { Character: mascot("dogs"), Scene: YardScene, strike: "#fff3a0", ledge: "inset-x-[-2%] h-[13%] rounded-[45%] bg-[#6fae4a] shadow-[0_6px_0_#8a6038]", frame: "bg-[#5f9c40]", day: true },
  christmas: { Character: mascot("christmas"), Scene: ChristmasScene, strike: "#ffd45c", ledge: "inset-x-[-2%] h-[13%] rounded-[45%] bg-[#f4f7ff] shadow-[0_6px_0_#9db4d6]", frame: "bg-[#0b1538]", night: true },
};

/** Rysunek albo zdjęcie, zależnie od ustawienia „Fotorealistyczne”. */
function withPhoto(look: CritterLook, { Character: Drawn, Scene: DrawnScene, ...rest }: Critter): Critter {
  const Character = (props: PenguinProps) => (usePhoto(look) ? <PhotoFigure look={look} {...props} /> : <Drawn {...props} />);
  const Scene = (props: SceneProps) => (usePhoto(look) ? <PhotoBackdrop className={props.className} /> : <DrawnScene {...props} />);
  return { ...rest, Character, Scene };
}

export const CRITTERS = Object.fromEntries(Object.entries(DRAWN).map(([look, critter]) => [look, withPhoto(look as CritterLook, critter)])) as Record<CritterLook, Critter>;
