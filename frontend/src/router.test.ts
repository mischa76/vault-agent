import { describe, expect, it } from "vitest";
import { parseRoute, routePath } from "./router";

describe("router", () => {
  it("round-trips project, run and perspective", () => {
    const path = routePath({ project: "bank-demo", run: "bank-demo:20261011T100000000000Z", perspective: "review" });
    expect(path).toBe("/p/bank-demo/r/bank-demo%3A20261011T100000000000Z/v/review");
    expect(parseRoute(path)).toEqual({ project: "bank-demo", run: "bank-demo:20261011T100000000000Z", perspective: "review" });
  });
  it("defaults to the project perspective without a run and to run with one", () => {
    expect(parseRoute("/").perspective).toBe("project");
    expect(parseRoute("/p/x/r/x:1").perspective).toBe("run");
    expect(parseRoute("/p/x/v/nonsense").perspective).toBe("project");
  });
  // C83: the rewrite to `run` is for an address that names no perspective — the „Project" tab of an
  // open run writes `…/v/project`, and that address is the project with the run still open.
  it("keeps the project perspective an address with a run names", () => {
    expect(parseRoute("/p/x/r/x:1/v/project")).toEqual({ project: "x", run: "x:1", perspective: "project" });
    expect(parseRoute(routePath({ project: "x", run: "x:1", perspective: "project" })).perspective).toBe("project");
    expect(parseRoute("/p/x/r/x:1/v/nonsense").perspective).toBe("run");   // names none it knows
    expect(parseRoute("/p/x/r/x:1/v/model").perspective).toBe("model");
  });
});
