import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import type { Run } from "./types";

// C85: a paused run a terminal's `vault-agent resume` is at work on. The page read the thread's
// half-way state as a sign-off checkpoint and offered its buttons; now it reads no checkpoint
// while the run folder's pointer carries the mark, asks the folder again every few seconds, and
// reads the checkpoint the terminal reached once the mark is gone.
const RUN = "bank:20261128T090000000000Z";
const answering = { since: "2026-11-28T10:00:00+01:00", pid: 4711, host: "vault-dev" };
const paused: Run = {
  id: RUN, status: "paused", started: "2026-11-28T09:00:00+00:00", finished: null,
  requirements: "req.md", schema: "schema.yml", existing_run: null, error: null, profiling: null, target_platform: "postgres",
  project: "bank", thread_id: "t1", out_dir: "/w/bank/runs/20261128T090000000000Z", cli_equivalents: ["vault-agent run /w/bank/inputs/req.md"],
  answering,
};
vi.mock("./api", () => ({
  ApiError: class extends Error {
    constructor(public status: number, public detail: string, public inUse: unknown = null) { super(detail); }
  },
  api: {
    graph: vi.fn(async () => ({ nodes: [] })),
    projects: vi.fn(async () => [{ id: "bank", name: "Bank", created: "2026-11-27T11:00:00+00:00" }]),
    project: vi.fn(async () => ({ id: "bank", name: "Bank", created: "2026-11-27T11:00:00+00:00", files: [], runs: [] })),
    run: vi.fn(),
    events: vi.fn(async () => ({ events: [], next: 0 })),
    checkpoint: vi.fn(async () => ({
      run: "bank:20261128T090000000000Z", phase: "signoff", blocked: true, decisions: 1, disclosures: 0, unresolved: [],
      links: [], resolutions: [], answers: [],
      items: [{ kind: "contract_owner", summary: "Contract has no owner", detail: "", source: "data_contract", group: "general", asset: "customer", role: "decision" }],
    })),
    continueRun: vi.fn(),
    artefacts: vi.fn(async () => []),
    projectCheck: vi.fn(async () => { throw new Error("no project check"); }),
    model: vi.fn(async () => { throw new Error("no model"); }),
  },
}));
import { api } from "./api";

const tab = (name: string | RegExp) => within(screen.getByRole("tablist")).getByRole("tab", { name });

describe("a run a terminal is at work on (C85)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    window.history.pushState(null, "", `/p/bank/r/${encodeURIComponent(RUN)}/v/run`);
  });
  afterEach(() => { vi.useRealTimers(); });

  it("reads no checkpoint while the terminal works, asks again, and reads the one the terminal reached", async () => {
    vi.mocked(api.run).mockResolvedValue(paused);
    render(<App />);

    expect(await screen.findByRole("status")).toHaveTextContent("is at work on this run since 2026-11-28T10:00:00+01:00");
    expect(screen.getByRole("contentinfo")).toHaveTextContent("a terminal is at work");
    expect(screen.queryByRole("button", { name: "Open the checkpoint" })).toBeNull();
    fireEvent.click(tab(/Review/));
    expect(await screen.findByText(/the next checkpoint appears here once that process reaches it/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Accept and continue" })).toBeNull();
    expect(api.checkpoint).not.toHaveBeenCalled();
    expect(api.run).toHaveBeenCalledTimes(1);

    // the page asks the run folder again; the terminal is still at work
    await act(async () => { await vi.advanceTimersByTimeAsync(2100); });
    expect(api.run).toHaveBeenCalledTimes(2);
    expect(api.checkpoint).not.toHaveBeenCalled();

    // the terminal has reached the sign-off: the mark is gone
    vi.mocked(api.run).mockResolvedValue({ ...paused, answering: null });
    await act(async () => { await vi.advanceTimersByTimeAsync(2100); });
    await waitFor(() => expect(api.checkpoint).toHaveBeenCalledTimes(1));
    expect(await screen.findByRole("button", { name: "Accept and continue" })).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).not.toHaveTextContent("a terminal is at work");

    // and the asking stops with it
    const asked = vi.mocked(api.run).mock.calls.length;
    await act(async () => { await vi.advanceTimersByTimeAsync(6500); });
    expect(vi.mocked(api.run).mock.calls.length).toBe(asked);
  });

  it("shows what the run is now when the workbench refuses to continue a run a terminal took up", async () => {
    const crashed: Run = { ...paused, status: "crashed", error: "RuntimeError: the modeler fell over", finished: "2026-11-28T09:01:00+00:00", answering: null };
    vi.mocked(api.run).mockResolvedValueOnce(crashed).mockResolvedValue({ ...crashed, answering });
    vi.mocked(api.continueRun).mockRejectedValue(new Error("409: a terminal's `vault-agent resume` is at work on run"));
    render(<App />);

    fireEvent.click(await screen.findByRole("button", { name: "Continue the run" }));

    expect(await screen.findByRole("status")).toHaveTextContent("process 4711 on vault-dev");
    expect(screen.queryByRole("button", { name: "Continue the run" })).toBeNull();
    expect(screen.getByText(/is at work on run/)).toBeInTheDocument();
  });
});
