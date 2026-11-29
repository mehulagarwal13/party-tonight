import { describe, expect, it } from "vitest";
import { PAGES } from "./pages/Legal";
import { SLUGS } from "./routes";

describe("legal routes", () => {
  it("lists every page that exists, so none is unreachable and none is a dead link", () => {
    expect([...SLUGS].sort()).toEqual(Object.keys(PAGES).sort());
  });
});
