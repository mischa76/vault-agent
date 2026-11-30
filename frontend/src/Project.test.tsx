import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProjectPerspective } from "./perspectives/Project";
import type { Project } from "./types";

// WP82: the start options the CLI has — profiling and the target platform — reach the API.
vi.mock("./api", () => ({
  // the real class's fields: the status, the message, and a 409's `in_use` (C50)
  ApiError: class extends Error {
    constructor(public status: number, public detail: string, public inUse: unknown = null) { super(detail); }
  },
  api: {
    startRun: vi.fn(async () => ({ id: "stores:1" })), addFile: vi.fn(),
    deleteFile: vi.fn(async () => ({ deleted: "prof.yml" })), deleteRun: vi.fn(async () => ({ deleted: "x" })),
    deleteProject: vi.fn(async () => ({ deleted: "stores" })),
    source: vi.fn(async () => ({ state: "unset", url: null, dialect: null, schemas: [] })),
    sourceTables: vi.fn(async () => []),
    readCatalogue: vi.fn(async () => ({
      file: { kind: "schema", name: "source_schema.yml", bytes: 10 }, command: "vault-agent source-schema --schema Person --out inputs/source_schema.yml",
      warnings: [], summary: { tables: 1, columns: 2, comments: 0, foreign_keys: 0 },
    })),
    settings: vi.fn(async () => ({
      settings: {},
      effective: { target_platform: "postgres", primary_model: "claude-sonnet-5-5", heavy_model: "claude-opus-5-5", anthropic_base_url: null },
      environment: { llm_provider: "anthropic", anthropic_api_key_set: false, primary_model: "claude-sonnet-5-5", heavy_model: "claude-opus-5-5", anthropic_base_url: null },
    })),
    // PUT /settings answers with the whole view, as GET does (app.py `put_settings`); a mock that
    // answered with the settings alone left the perspective reading `environment` of nothing.
    saveSettings: vi.fn(async (_id: string, body: unknown) => ({
      settings: body,
      effective: { target_platform: "postgres", primary_model: "claude-sonnet-5-5", heavy_model: "claude-opus-5-5", anthropic_base_url: null },
      environment: { llm_provider: "anthropic", anthropic_api_key_set: false, primary_model: "claude-sonnet-5-5", heavy_model: "claude-opus-5-5", anthropic_base_url: null },
    })),
  },
}));
import { api, ApiError } from "./api";

const project: Project = {
  id: "stores", name: "Stores", created: "2026-10-24T10:00:00+00:00",
  files: [
    { kind: "requirements", name: "req.md", bytes: 10 },
    { kind: "schema", name: "schema.yml", bytes: 10 },
    { kind: "profiling", name: "prof.yml", bytes: 10 },
  ],
  runs: [],
};

describe("Project — starting a run (WP82)", () => {
  it("offers the profiling file and the platform, and sends both with the start", async () => {
    const onOpenRun = vi.fn();
    render(<ProjectPerspective project={project} onChanged={() => undefined} onOpenRun={onOpenRun} onDeleted={() => undefined} busy={false} />);
    expect(screen.getByLabelText("profiling")).toHaveValue("");
    expect(screen.getByLabelText("target platform")).toHaveValue("postgres");
    fireEvent.change(screen.getByLabelText("profiling"), { target: { value: "prof.yml" } });
    fireEvent.change(screen.getByLabelText("target platform"), { target: { value: "databricks" } });
    fireEvent.click(screen.getByRole("button", { name: "Run the generator" }));
    fireEvent.click(screen.getByRole("button", { name: "Start the run" }));   // C55: one confirm
    await waitFor(() => expect(onOpenRun).toHaveBeenCalled());
    expect(api.startRun).toHaveBeenCalledWith("stores", expect.objectContaining({
      requirements: "req.md", schema: "schema.yml", existing_run: null,
      profiling: "prof.yml", target_platform: "databricks",
    }));
    expect(onOpenRun).toHaveBeenCalledWith("stores:1");
  });
});

// C83: the start form was built anew whenever the Project perspective was shown — the first
// requirements document, the first schema and no profile, whatever had been chosen. Its choices are
// kept per project for the tab's session.
describe("Project — the start form keeps its choices (C83)", () => {
  const several: Project = {
    ...project,
    files: [
      { kind: "requirements", name: "first_requirements.md", bytes: 10 },
      { kind: "requirements", name: "second_requirements.md", bytes: 10 },
      { kind: "schema", name: "a_schema.yml", bytes: 10 },
      { kind: "schema", name: "b_schema.yml", bytes: 10 },
      { kind: "profiling", name: "prof.yml", bytes: 10 },
    ],
    runs: [
      { id: "stores:20261031T100000000000Z", status: "finished", started: "", finished: "", requirements: "first_requirements.md", schema: "a_schema.yml", existing_run: null, error: null, profiling: null, target_platform: "postgres" },
    ],
  };
  const show = (p: Project) => render(<ProjectPerspective project={p} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
  const choose = () => {
    fireEvent.change(screen.getByLabelText("requirements"), { target: { value: "second_requirements.md" } });
    fireEvent.change(screen.getByLabelText("source schema (grounding)"), { target: { value: "b_schema.yml" } });
    fireEvent.change(screen.getByLabelText("profiling"), { target: { value: "prof.yml" } });
    fireEvent.change(screen.getByLabelText("extend an earlier run (brownfield)"), { target: { value: "stores:20261031T100000000000Z" } });
  };

  it("shows the last choices when the perspective is shown again", () => {
    const first = show(several);
    expect(screen.getByLabelText("requirements")).toHaveValue("first_requirements.md");
    choose();
    first.unmount();   // another perspective, a run opened, the way back
    show(several);
    expect(screen.getByLabelText("requirements")).toHaveValue("second_requirements.md");
    expect(screen.getByLabelText("source schema (grounding)")).toHaveValue("b_schema.yml");
    expect(screen.getByLabelText("profiling")).toHaveValue("prof.yml");
    expect(screen.getByLabelText("extend an earlier run (brownfield)")).toHaveValue("stores:20261031T100000000000Z");
  });

  it("keeps them per project", () => {
    const first = show(several);
    choose();
    first.unmount();
    show({ ...several, id: "other", runs: [] });
    expect(screen.getByLabelText("requirements")).toHaveValue("first_requirements.md");
    expect(screen.getByLabelText("source schema (grounding)")).toHaveValue("a_schema.yml");
    expect(screen.getByLabelText("profiling")).toHaveValue("");
  });

  it("takes a remembered file that is gone for no choice: the first listed, as on a fresh form", () => {
    const first = show(several);
    choose();
    first.unmount();
    show({ ...several, files: several.files.filter((f) => !["second_requirements.md", "b_schema.yml", "prof.yml"].includes(f.name)), runs: [] });
    expect(screen.getByLabelText("requirements")).toHaveValue("first_requirements.md");
    expect(screen.getByLabelText("source schema (grounding)")).toHaveValue("a_schema.yml");
    expect(screen.getByLabelText("profiling")).toHaveValue("");
    expect(screen.getByLabelText("extend an earlier run (brownfield)")).toHaveValue("");
  });

  it("leaves the platform to the project's settings", async () => {
    const first = show(several);
    fireEvent.change(screen.getByLabelText("target platform"), { target: { value: "databricks" } });
    first.unmount();
    show(several);
    await waitFor(() => expect(api.settings).toHaveBeenCalled());
    expect(screen.getByLabelText("target platform")).toHaveValue("postgres");
  });

  it("works as a fresh form where the storage cannot be used", () => {
    const get = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
    const set = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
    show(several);
    choose();
    expect(screen.getByLabelText("requirements")).toHaveValue("second_requirements.md");
    get.mockRestore(); set.mockRestore();
  });

  it("forgets a project's choices when the project is deleted", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const onDeleted = vi.fn();
    render(<ProjectPerspective project={several} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={onDeleted} busy={false} />);
    choose();
    expect(window.sessionStorage.getItem("vault-agent:start-form:stores")).toContain("second_requirements.md");
    fireEvent.click(screen.getByRole("button", { name: "delete project" }));
    await waitFor(() => expect(onDeleted).toHaveBeenCalled());
    expect(window.sessionStorage.getItem("vault-agent:start-form:stores")).toBeNull();
  });

  it("reads something that is not its own record as nothing", () => {
    window.sessionStorage.setItem("vault-agent:start-form:stores", "[1, 2");
    show(several);
    expect(screen.getByLabelText("requirements")).toHaveValue("first_requirements.md");
  });
});

// WP112 (C2): deleting — a file, a run, the project — asks first and goes through the API.
describe("Project — deleting (WP112)", () => {
  const withRuns: Project = {
    ...project,
    runs: [
      { id: "stores:20261031T100000000000Z", status: "finished", started: "", finished: "", requirements: "req.md", schema: "schema.yml", existing_run: null, error: null, profiling: null, target_platform: "postgres" },
      { id: "stores:20261031T110000000000Z", status: "paused", started: "", finished: null, requirements: "req.md", schema: "schema.yml", existing_run: null, error: null, profiling: null, target_platform: "postgres" },
    ],
  };

  it("deletes a file after confirmation and not without it", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    const onChanged = vi.fn();
    render(<ProjectPerspective project={withRuns} onChanged={onChanged} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    fireEvent.click(screen.getByRole("button", { name: "delete file prof.yml" }));
    expect(api.deleteFile).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "delete file prof.yml" }));
    await screen.findByRole("button", { name: "delete file prof.yml" });
    expect(api.deleteFile).toHaveBeenCalledWith("stores", "prof.yml");
    expect(onChanged).toHaveBeenCalled();
    confirm.mockRestore();
  });

  it("offers to delete a finished run, not a paused one, and the project after confirmation", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const onDeleted = vi.fn();
    render(<ProjectPerspective project={withRuns} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={onDeleted} busy={false} />);
    expect(screen.getByRole("button", { name: "delete run 20261031T110000000000Z" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "delete run 20261031T100000000000Z" }));
    await screen.findByRole("button", { name: "delete run 20261031T100000000000Z" });
    expect(api.deleteRun).toHaveBeenCalledWith("stores:20261031T100000000000Z");
    fireEvent.click(screen.getByRole("button", { name: "delete project" }));
    await screen.findByRole("button", { name: "delete project" });
    expect(api.deleteProject).toHaveBeenCalledWith("stores");
    expect(onDeleted).toHaveBeenCalled();
  });
});

// WP113 (C3): the project's settings — platform, model ids, base URL — shown, saved, and the
// secrets only as "set"/"not set".
describe("Project — settings (WP113)", () => {
  it("shows the effective settings and saves what was typed", async () => {
    render(<ProjectPerspective project={project} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    expect(await screen.findByDisplayValue("claude-sonnet-5-5")).toBeInTheDocument();
    expect(screen.getByText(/API key/)).toHaveTextContent("not set");
    fireEvent.change(screen.getByLabelText("anthropic base URL"), { target: { value: "http://proxy.local:8080" } });
    fireEvent.change(screen.getByLabelText("primary model"), { target: { value: "my-model" } });
    fireEvent.click(screen.getByRole("button", { name: "save settings" }));
    await screen.findByRole("button", { name: "save settings" });
    expect(api.saveSettings).toHaveBeenCalledWith("stores", expect.objectContaining({
      anthropic_base_url: "http://proxy.local:8080", primary_model: "my-model",
    }));
  });
});

// WP114 (C3): the naming profile in the settings — saved with the rest.
describe("Project — naming profile (WP114)", () => {
  it("saves the naming profile's fields", async () => {
    render(<ProjectPerspective project={project} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    await screen.findByDisplayValue("claude-sonnet-5-5");
    fireEvent.change(screen.getByLabelText("staging prefix"), { target: { value: "stage_" } });
    fireEvent.change(screen.getByLabelText("technical case"), { target: { value: "lower" } });
    fireEvent.click(screen.getByRole("button", { name: "save settings" }));
    await screen.findByRole("button", { name: "save settings" });
    expect(api.saveSettings).toHaveBeenCalledWith("stores", expect.objectContaining({
      naming: expect.objectContaining({ staging_prefix: "stage_", technical_case: "lower" }),
    }));
  });
});

// C59 (ADR-0022): delivery tracking is a project setting — unchecked unless pinned, saved with the rest.
describe("Project — delivery tracking (C59)", () => {
  it("is unchecked by default and saved as pinned once checked", async () => {
    render(<ProjectPerspective project={project} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    await screen.findByDisplayValue("claude-sonnet-5-5");
    const box = screen.getByLabelText("track deliveries") as HTMLInputElement;
    expect(box.checked).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "save settings" }));
    await screen.findByRole("button", { name: "save settings" });
    expect(api.saveSettings).toHaveBeenLastCalledWith("stores", expect.objectContaining({ track_deliveries: null }));
    fireEvent.click(box);
    fireEvent.click(screen.getByRole("button", { name: "save settings" }));
    await waitFor(() => expect(api.saveSettings).toHaveBeenLastCalledWith("stores", expect.objectContaining({ track_deliveries: true })));
  });

  it("shows a project's pin", async () => {
    vi.mocked(api.settings).mockResolvedValueOnce({
      settings: { track_deliveries: true },
      effective: { target_platform: "postgres", primary_model: "claude-sonnet-5-5", heavy_model: "claude-opus-5-5", anthropic_base_url: null },
      environment: { llm_provider: "anthropic", anthropic_api_key_set: false, primary_model: "claude-sonnet-5-5", heavy_model: "claude-opus-5-5", anthropic_base_url: null },
    });
    render(<ProjectPerspective project={project} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    await waitFor(() => expect((screen.getByLabelText("track deliveries") as HTMLInputElement).checked).toBe(true));
  });
});

// WP119 follow-up (2026-11-07): a catalogue read in the Source section is the run's schema
// at once, as an uploaded one is — otherwise the form stays on „none" and the run is ungrounded.
describe("Project — the Source section's file is selected for the run (WP119)", () => {
  it("selects the catalogue just read as the source schema", async () => {
    vi.mocked(api.source).mockResolvedValueOnce({ state: "ok", url: "postgresql://vault:***@localhost/vault", dialect: "postgresql", schemas: ["Person"] });
    const bare: Project = { ...project, files: [{ kind: "requirements", name: "req.md", bytes: 10 }] };
    const { rerender } = render(<ProjectPerspective project={bare} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    fireEvent.click(await screen.findByLabelText("schema Person"));
    fireEvent.click(screen.getByRole("button", { name: "read catalogue" }));
    await waitFor(() => expect(api.readCatalogue).toHaveBeenCalled());
    const withSchema: Project = { ...bare, files: [...bare.files, { kind: "schema", name: "source_schema.yml", bytes: 10 }] };
    rerender(<ProjectPerspective project={withSchema} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    await waitFor(() => expect(screen.getByLabelText("source schema (grounding)")).toHaveValue("source_schema.yml"));
  });
});

// C55: a run was started with another requirements document than the one the user had selected.
// Whatever the cause, the start now shows what it will read and asks once; the names are compared.
describe("Project — the start shows its inputs and asks once (C55)", () => {
  afterEach(() => vi.mocked(api.startRun).mockClear());
  const chain: Project = {
    ...project,
    files: [
      { kind: "requirements", name: "person_requirements.md", bytes: 10 },
      { kind: "requirements", name: "hr_requirements.md", bytes: 10 },
      { kind: "requirements", name: "production_requirements.md", bytes: 10 },
      { kind: "schema", name: "source_schema.yml", bytes: 10 },
      { kind: "profiling", name: "profiling.yml", bytes: 10 },
      { kind: "schema", name: "production_source_schema.yml", bytes: 10 },
      { kind: "profiling", name: "production_profiling.yml", bytes: 10 },
    ],
    runs: [{ id: "stores:20261107T171854517087Z", status: "finished", started: "", finished: "", requirements: "hr_requirements.md", schema: "source_schema.yml", existing_run: null, error: null, profiling: "profiling.yml", target_platform: "postgres" }],
  };
  const choose = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const panel = () => within(screen.getByRole("group", { name: "the run's inputs" }));

  it("calls nothing on the first press, lists what the start will read, and sends exactly that", async () => {
    const onOpenRun = vi.fn();
    render(<ProjectPerspective project={chain} onChanged={() => undefined} onOpenRun={onOpenRun} onDeleted={() => undefined} busy={false} />);
    choose("requirements", "production_requirements.md");
    choose("source schema (grounding)", "production_source_schema.yml");
    choose("profiling", "production_profiling.yml");
    choose("extend an earlier run (brownfield)", "stores:20261107T171854517087Z");
    fireEvent.click(screen.getByRole("button", { name: "Run the generator" }));
    expect(api.startRun).not.toHaveBeenCalled();
    expect(panel().getByText("production_requirements.md")).toBeInTheDocument();
    expect(panel().getByText("production_source_schema.yml")).toBeInTheDocument();
    expect(panel().getByText("production_profiling.yml")).toBeInTheDocument();
    expect(panel().getByText("20261107T171854517087Z")).toBeInTheDocument();
    expect(panel().getByText("postgres")).toBeInTheDocument();
    expect(panel().queryByRole("alert")).toBeNull();
    fireEvent.click(panel().getByRole("button", { name: "Start the run" }));
    await waitFor(() => expect(onOpenRun).toHaveBeenCalledWith("stores:1"));
    expect(api.startRun).toHaveBeenCalledTimes(1);
    expect(api.startRun).toHaveBeenCalledWith("stores", expect.objectContaining({
      requirements: "production_requirements.md", schema: "production_source_schema.yml",
      profiling: "production_profiling.yml", existing_run: "stores:20261107T171854517087Z", target_platform: "postgres",
    }));
  });

  it("warns where the schema and the profile are named like another requirements document", () => {
    render(<ProjectPerspective project={chain} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    choose("requirements", "hr_requirements.md");
    choose("source schema (grounding)", "production_source_schema.yml");
    choose("profiling", "production_profiling.yml");
    fireEvent.click(screen.getByRole("button", { name: "Run the generator" }));
    const alerts = panel().getAllByRole("alert").map((a) => a.textContent);
    expect(alerts).toEqual([
      "production_source_schema.yml is named like production_requirements.md, not like the selected hr_requirements.md",
      "production_profiling.yml is named like production_requirements.md, not like the selected hr_requirements.md",
    ]);
    expect(panel().getByRole("button", { name: "Start the run" })).toBeEnabled();   // a hint, no refusal
  });

  it("goes back to the form without a start, and says so where a run has no schema", () => {
    render(<ProjectPerspective project={chain} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    choose("source schema (grounding)", "");
    fireEvent.click(screen.getByRole("button", { name: "Run the generator" }));
    expect(panel().getByText("none — the run is ungrounded")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run the generator" })).toBeNull();   // one primary
    fireEvent.click(panel().getByRole("button", { name: "change the inputs" }));
    expect(screen.queryByRole("group", { name: "the run's inputs" })).toBeNull();
    expect(screen.getByRole("button", { name: "Run the generator" })).toBeEnabled();
    expect(api.startRun).not.toHaveBeenCalled();
  });

  it("does not send a document the project no longer lists", () => {
    const { rerender } = render(<ProjectPerspective project={chain} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    choose("requirements", "hr_requirements.md");
    const without: Project = { ...chain, files: chain.files.filter((f) => f.name !== "hr_requirements.md") };
    rerender(<ProjectPerspective project={without} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    expect(screen.getByLabelText("requirements")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Run the generator" })).toBeDisabled();
  });
});

// C50: an input a run has read is not replaced — the API's 409 names the runs and a free name, and
// the page offers that name for the file it already holds.
describe("an input a run has read is kept (C50)", () => {
  afterEach(() => vi.clearAllMocks());
  const inUse = { name: "schema.yml", readers: ["stores:20261107T101620658215Z"], free_name: "schema_2.yml" };
  const attach = () => {
    const file = new File(["source_schemas: []"], "schema.yml", { type: "text/yaml" });
    fireEvent.change(screen.getByLabelText("attach schema"), { target: { files: [file] } });
  };

  it("says which run read it and stores the file under the offered name on one press", async () => {
    vi.mocked(api.addFile).mockRejectedValueOnce(new ApiError(409, "input file 'schema.yml' is kept", inUse)).mockResolvedValueOnce({ kind: "schema", name: "schema_2.yml", bytes: 18 });
    const onChanged = vi.fn();
    render(<ProjectPerspective project={project} onChanged={onChanged} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    attach();
    const note = await screen.findByRole("alert", { name: "the input is kept" });
    expect(note).toHaveTextContent("schema.yml is kept: run stores:20261107T101620658215Z read it");
    expect(note).toHaveTextContent("Nothing was replaced.");
    expect(onChanged).not.toHaveBeenCalled();
    fireEvent.click(within(note).getByRole("button", { name: "attach as schema_2.yml" }));
    await waitFor(() => expect(api.addFile).toHaveBeenLastCalledWith("stores", "schema", "schema_2.yml", "source_schemas: []"));
    await waitFor(() => expect(screen.queryByRole("alert", { name: "the input is kept" })).toBeNull());
    expect(onChanged).toHaveBeenCalledTimes(1);
  });

  it("leaves it on a word, without a second request", async () => {
    vi.mocked(api.addFile).mockRejectedValueOnce(new ApiError(409, "input file 'schema.yml' is kept", inUse));
    render(<ProjectPerspective project={project} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    attach();
    const note = await screen.findByRole("alert", { name: "the input is kept" });
    fireEvent.click(within(note).getByRole("button", { name: "leave it" }));
    expect(screen.queryByRole("alert", { name: "the input is kept" })).toBeNull();
    expect(api.addFile).toHaveBeenCalledTimes(1);
  });

  it("offers nothing for a refusal that names no run", async () => {
    vi.mocked(api.addFile).mockRejectedValueOnce(new ApiError(400, "schema.yml: the schema declares no tables"));
    render(<ProjectPerspective project={project} onChanged={() => undefined} onOpenRun={() => undefined} onDeleted={() => undefined} busy={false} />);
    attach();
    expect(await screen.findByText("schema.yml: the schema declares no tables")).toBeInTheDocument();
    expect(screen.queryByRole("alert", { name: "the input is kept" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^attach as/ })).toBeNull();
  });
});
