import { describe, expect, it } from "vitest";
import { keyToBytes } from "./usePush";

describe("keyToBytes", () => {
  it("turns the public key text into the bytes the browser wants", () => {
    const bytes = keyToBytes("BEl62iUYgUivxIkv69yViEuiBIa40HI80NM9aJmM");
    expect(bytes[0]).toBe(0x04); // an uncompressed P-256 point starts with 4
    expect(bytes.length).toBe(30);
  });
  it("handles url-safe characters and missing padding", () => {
    expect(Array.from(keyToBytes("-_8"))).toEqual([0xfb, 0xff]);
  });
});
