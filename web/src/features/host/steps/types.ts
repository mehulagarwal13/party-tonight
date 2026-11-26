import type { PartyOut } from "../../../lib/types";

export type StepProps = {
  party?: PartyOut; // undefined only while creating the very first step
  onSaved: (p: PartyOut, next?: number) => void;
  goTo: (step: number) => void;
};

/** Fields the server says cannot change because guests have booked. */
export const isLocked = (party: PartyOut | undefined, field: string): boolean => !!party?.locked_fields.includes(field);
