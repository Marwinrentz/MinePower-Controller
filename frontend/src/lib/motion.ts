/** Gemeinsamer Halt für laufende Zeichenflächen: Solange ein Blatt offen ist,
 *  gehört die Rechenzeit dem Blatt. */
let held = false;
export const holdMotion = (hold: boolean) => { held = hold; };
export const motionHeld = () => held;
