import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ProjectSection, RunPerspective } from "./perspectives/Run";
import type { ProjectCheck, Run } from "./types";

const check: ProjectCheck = {
  run: "bank:1", staging_models: 5, unresolved: ["stg_customer_details"], inferred: ["stg_account_customer"],
  dbt: { version: "1.9.10", adapter: "postgres" },
  parse: { status: "failed", adapter: "postgres", seconds: 12.5, errors: ["Compilation Error", "depends on a node named 'raw_x'"], log: "/x/.vault-agent/dbt-parse.log", command: "dbt parse" },
};

describe("Project section (WP78)", () => {
  it("shows unresolved and inferred stages, the dbt availability and the last parse", () => {
    const onParse = vi.fn();
    render(<ProjectSection check={check} onParse={onParse} parsing={false} />);
    expect(screen.getByText("1 unresolved")).toBeInTheDocument();
    expect(screen.getByText("stg_customer_details")).toBeInTheDocument();
    expect(screen.getByText("1 inferred")).toBeInTheDocument();
    expect(screen.getByText("dbt-core 1.9.10 with postgres")).toBeInTheDocument();
    expect(screen.getByText("failed")).toBeInTheDocument();
    expect(screen.getByText(/depends on a node named 'raw_x'/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "dbt parse" }));
    expect(onParse).toHaveBeenCalledTimes(1);
  });
  it("says so when no project is written and disables the button without dbt", () => {
    render(<ProjectSection check={{ ...check, staging_models: 0 }} onParse={() => undefined} parsing={false} />);
    expect(screen.getByText(/No dbt project written yet/)).toBeInTheDocument();
    render(<ProjectSection check={{ ...check, dbt: null, parse: null }} onParse={() => undefined} parsing={false} />);
    expect(screen.getByRole("button", { name: "dbt parse" })).toBeDisabled();
    expect(screen.getByText("not installed in the workbench's environment")).toBeInTheDocument();
  });
});

// C82: a run answered by `vault-agent resume` in a terminal — the record says that it was noticed;
// the command is the terminal's and is not in the list.
describe("Run — answered in a terminal (C82)", () => {
  const run: Run = {
    id: "bank:20261127T120000000000Z", status: "finished", started: "2026-11-27T12:00:00+00:00", finished: "2026-11-27T12:04:00+00:00",
    requirements: "req.md", schema: "schema.yml", existing_run: null, error: null, profiling: null, target_platform: "postgres",
    project: "bank", thread_id: "t1", out_dir: "/w/bank/runs/20261127T120000000000Z", cli_equivalents: ["vault-agent run /w/bank/inputs/req.md --out /w/bank/runs/20261127T120000000000Z"],
  };
  const props = { events: [], nodes: [], check: null, onReview: () => undefined, onCancel: () => undefined, onContinue: () => undefined, onDiscard: () => undefined, busy: false };

  it("says that the run was answered in a terminal, when it was noticed, and that the command is missing", () => {
    render(<RunPerspective {...props} run={{ ...run, terminal: [{ noticed: "2026-11-27T12:05:00+00:00", status: "finished" }] }} />);
    const note = screen.getByRole("note");
    expect(note).toHaveTextContent("answered in a terminal");
    expect(note).toHaveTextContent("finished, noticed 2026-11-27T12:05:00+00:00");
    expect(note).toHaveTextContent("its command is not recorded here");
  });
  it("says nothing on a run the workbench answered itself", () => {
    render(<RunPerspective {...props} run={run} />);
    expect(screen.queryByRole("note")).toBeNull();
  });
  // C82, follow-up: `resume` records its own command in a workbench's folder — the list is whole again.
  const answered = "vault-agent resume --out /w/bank/runs/20261127T120000000000Z --owner 'customer=Jane <j@example.com>'";
  it("says which command ran in a terminal where the terminal recorded it", () => {
    render(<RunPerspective {...props} run={{
      ...run, cli_equivalents: [...run.cli_equivalents, answered],
      terminal: [{ noticed: "2026-11-27T12:05:00+00:00", status: "finished" }],
      terminal_commands: [{ at: "2026-11-27T13:04:30+01:00", command: answered }],
    }} />);
    const note = screen.getByRole("note");
    expect(note).toHaveTextContent("answered in a terminal");
    expect(note).toHaveTextContent("1 of the commands above ran there (2026-11-27T13:04:30+01:00)");
    expect(note).toHaveTextContent("finished, noticed 2026-11-27T12:05:00+00:00");
    expect(note).not.toHaveTextContent("not recorded");
  });
  it("says so as well while the run waits at the next checkpoint and nothing was noticed", () => {
    render(<RunPerspective {...props} run={{
      ...run, status: "paused", finished: null, cli_equivalents: [...run.cli_equivalents, answered],
      terminal_commands: [{ at: "2026-11-27T13:04:30+01:00", command: answered }],
    }} />);
    expect(screen.getByRole("note")).toHaveTextContent("1 of the commands above ran there");
  });

  // C85: while the terminal's `resume` works on the run, its thread is half-way — the page says who
  // is at work and offers nothing that would put a second process on the thread.
  const answering = { since: "2026-11-28T10:00:00+01:00", pid: 4711, host: "vault-dev" };
  it("says that a terminal is at work on a paused run and offers no checkpoint", () => {
    render(<RunPerspective {...props} run={{ ...run, status: "paused", finished: null, answering }} />);
    expect(screen.getByRole("status")).toHaveTextContent("is at work on this run since 2026-11-28T10:00:00+01:00 (process 4711 on vault-dev)");
    expect(screen.queryByRole("button", { name: "Open the checkpoint" })).toBeNull();
  });
  // C87: the mark says who set it — a workbench marks its own work too, and another one's is named so.
  it("names a terminal's resume, or another workbench, as the one at work", () => {
    const { unmount } = render(<RunPerspective {...props} run={{ ...run, status: "paused", finished: null, answering: { ...answering, by: "terminal" } }} />);
    expect(screen.getByRole("status")).toHaveTextContent("A terminal's vault-agent resume is at work on this run");
    unmount();
    render(<RunPerspective {...props} run={{ ...run, status: "paused", finished: null, answering: { ...answering, by: "workbench" } }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Another workbench is at work on this run since");
    expect(screen.queryByRole("button", { name: "Open the checkpoint" })).toBeNull();
  });
  it("offers neither continue nor discard for a crashed run a terminal is continuing", () => {
    render(<RunPerspective {...props} run={{ ...run, status: "crashed", error: "RuntimeError: x", answering }} />);
    expect(screen.getByRole("status")).toHaveTextContent("process 4711 on vault-dev");
    expect(screen.queryByRole("button", { name: "Continue the run" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Discard the run" })).toBeNull();
  });
  it("offers the checkpoint and the continue again once nobody is at work", () => {
    const { unmount } = render(<RunPerspective {...props} run={{ ...run, status: "paused", finished: null, answering: null }} />);
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.getByRole("button", { name: "Open the checkpoint" })).toBeInTheDocument();
    unmount();
    render(<RunPerspective {...props} run={{ ...run, status: "interrupted", answering: null }} />);
    expect(screen.getByRole("button", { name: "Continue the run" })).toBeInTheDocument();
  });
});
