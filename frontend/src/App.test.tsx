import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

// C83: with a run open the tab bar offers „Project" beside „Run"; the tab did nothing — the route
// turned `project` back into `run` whenever a run was open. The tab now shows the project and the
// run stays open: its address, its status line, its tabs, without a second read of the run.
const RUN = "bank:20261127T120000000000Z";
vi.mock("./api", () => ({
  ApiError: class extends Error {
    constructor(public status: number, public detail: string, public inUse: unknown = null) { super(detail); }
  },
  api: {
    graph: vi.fn(async () => ({ nodes: [] })),
    projects: vi.fn(async () => [{ id: "bank", name: "Bank", created: "2026-11-27T11:00:00+00:00" }]),
    project: vi.fn(async () => ({
      id: "bank", name: "Bank", created: "2026-11-27T11:00:00+00:00",
      files: [{ kind: "requirements", name: "req.md", bytes: 10 }, { kind: "requirements", name: "second.md", bytes: 10 }, { kind: "schema", name: "schema.yml", bytes: 10 }],
      runs: [{ id: "bank:20261127T120000000000Z", status: "finished", started: "2026-11-27T12:00:00+00:00", finished: "2026-11-27T12:04:00+00:00", requirements: "req.md", schema: "schema.yml", existing_run: null, error: null, profiling: null, target_platform: "postgres" }],
    })),
    run: vi.fn(async () => ({
      id: "bank:20261127T120000000000Z", status: "finished", started: "2026-11-27T12:00:00+00:00", finished: "2026-11-27T12:04:00+00:00",
      requirements: "req.md", schema: "schema.yml", existing_run: null, error: null, profiling: null, target_platform: "postgres",
      project: "bank", thread_id: "t1", out_dir: "/w/bank/runs/20261127T120000000000Z", cli_equivalents: ["vault-agent run /w/bank/inputs/req.md"],
    })),
    events: vi.fn(async () => ({ events: [], next: 0 })),
    deleteRun: vi.fn(async () => ({ deleted: "bank:20261127T120000000000Z", project: "bank" })),
    artefacts: vi.fn(async () => []),
    projectCheck: vi.fn(async () => { throw new Error("no project check"); }),
    model: vi.fn(async () => { throw new Error("no model"); }),
    source: vi.fn(async () => ({ state: "unset", url: null, dialect: null, schemas: [] })),
    settings: vi.fn(async () => ({
      settings: {},
      effective: { target_platform: "postgres", primary_model: "claude-sonnet-5-5", heavy_model: "claude-opus-5-5", anthropic_base_url: null },
      environment: { llm_provider: "anthropic", anthropic_api_key_set: false, primary_model: "claude-sonnet-5-5", heavy_model: "claude-opus-5-5", anthropic_base_url: null },
    })),
  },
}));
import { api } from "./api";

const tab = (name: string) => within(screen.getByRole("tablist")).getByRole("tab", { name });

describe("the Project tab of an open run (C83)", () => {
  beforeEach(() => { vi.clearAllMocks(); window.history.pushState(null, "", `/p/bank/r/${encodeURIComponent(RUN)}/v/run`); });

  it("shows the project and leaves the run open", async () => {
    render(<App />);
    expect(await screen.findByRole("heading", { name: "CLI equivalents" })).toBeInTheDocument();
    expect(tab("Run")).toHaveAttribute("aria-selected", "true");

    fireEvent.click(tab("Project"));

    expect(await screen.findByRole("heading", { name: "Start a run" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "CLI equivalents" })).toBeNull();
    expect(tab("Project")).toHaveAttribute("aria-selected", "true");
    expect(tab("Run")).toHaveAttribute("aria-selected", "false");
    expect(window.location.pathname).toBe(`/p/bank/r/${encodeURIComponent(RUN)}/v/project`);
    expect(screen.getByRole("contentinfo")).toHaveTextContent("finished");   // the run's status line

    fireEvent.click(tab("Run"));

    expect(await screen.findByRole("heading", { name: "CLI equivalents" })).toBeInTheDocument();
    expect(api.run).toHaveBeenCalledTimes(1);   // the same open run, not read anew
  });

  // The tab makes a new case reachable: the open run deleted from the project's history.
  it("closes the run when it is deleted from the project's history", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<App />);
    await screen.findByRole("heading", { name: "CLI equivalents" });
    fireEvent.click(tab("Project"));
    fireEvent.click(await screen.findByRole("button", { name: /^delete run / }));
    await waitFor(() => expect(api.deleteRun).toHaveBeenCalledWith(RUN));
    await waitFor(() => expect(window.location.pathname).toBe("/p/bank/v/project"));
    expect(within(screen.getByRole("tablist")).queryByRole("tab", { name: "Run" })).toBeNull();
    // waited for: the address changes first, the run is dropped by the effect that follows it (the
    // bare assertion failed 1 run in 16 here, 2026-11-28)
    await waitFor(() => expect(screen.getByRole("contentinfo")).toHaveTextContent("no run selected"));
  });

  it("opens a run's address that names no perspective on the run", async () => {
    window.history.pushState(null, "", `/p/bank/r/${encodeURIComponent(RUN)}`);
    render(<App />);
    expect(await screen.findByRole("heading", { name: "CLI equivalents" })).toBeInTheDocument();
    await waitFor(() => expect(tab("Run")).toHaveAttribute("aria-selected", "true"));
  });
});
