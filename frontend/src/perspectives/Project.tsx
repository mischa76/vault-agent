import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { formatBytes, inputNameWarnings } from "../derive";
import { DEFAULT_NAMING, PLATFORMS, type InputInUse, type NamingProfile, type Platform, type Project, type ProjectFile, type ProjectSettingsView, type RunSummary } from "../types";
import { Button, Dot, Empty, ErrorNote, FileButton, KV, Pill, Section } from "../components/ui";
import { SourceSection } from "../components/Source";
import { forgetStart, recallStart, rememberStart } from "../startForm";

// A browser upload is text: .md/.txt requirements and .yml/.yaml/.json schemas. A PDF
// requirements document goes through the CLI (`vault-agent run file.pdf`), as the hint says.
const ACCEPT: Record<ProjectFile["kind"], string> = {
  requirements: ".md,.txt", schema: ".yml,.yaml,.json", profiling: ".yml,.yaml,.json",
};

// `onRunDeleted`: the app closes a run that was open when its entry here was deleted (C83 — since the
// „Project" tab works with a run open, the open run's own entry is within reach).
export function ProjectPerspective({ project, onChanged, onOpenRun, onDeleted, onRunDeleted, busy }: {
  project: Project; onChanged: () => void; onOpenRun: (runId: string) => void; onDeleted: () => void;
  onRunDeleted?: (runId: string) => void; busy: boolean;
}) {
  const [error, setError] = useState<string | null>(null);
  const [kept, setKept] = useState<(InputInUse & { kind: ProjectFile["kind"]; content: string }) | null>(null);
  const requirements = project.files.filter((f) => f.kind === "requirements");
  const schemas = project.files.filter((f) => f.kind === "schema");
  const profilings = project.files.filter((f) => f.kind === "profiling");
  const finished = project.runs.filter((r) => r.status === "finished");
  // C83: the form starts from what was chosen last for this project in this tab (`startForm.ts`);
  // a remembered file that is no longer listed is no choice — the first listed, as on a fresh form.
  const [last] = useState(() => recallStart(project.id));
  const among = (name: string | undefined, files: { name: string }[]) =>
    (name !== undefined && (name === "" || files.some((f) => f.name === name)) ? name : undefined);
  const [req, setReq] = useState(among(last.req || undefined, requirements) ?? requirements[0]?.name ?? "");
  const [schema, setSchema] = useState(among(last.schema, schemas) ?? schemas[0]?.name ?? "");
  const [existing, setExisting] = useState(last.existing ?? "");
  // WP82: the CLI's --profiling and --target-platform, so a workbench run equals a CLI run.
  const [profiling, setProfiling] = useState(last.profiling ?? "");
  const [platform, setPlatform] = useState<Platform>("postgres");
  // WP91: Business Vault — a PIT per hub with two or more descriptive satellites, over a bounded spine.
  const [pit, setPit] = useState(last.pit ?? false);
  const [asOfStart, setAsOfStart] = useState(last.asOfStart ?? "");
  const [asOfEnd, setAsOfEnd] = useState(last.asOfEnd ?? "");
  const [grain, setGrain] = useState<"day" | "month">(last.grain ?? "day");
  // WP115: bridges along link paths, one path per line — `hub,link,hub[,link,hub…]`, `hub:role`.
  const [bridgeText, setBridgeText] = useState(last.bridgeText ?? "");
  useEffect(() => {
    rememberStart(project.id, { req, schema, profiling, existing, pit, asOfStart, asOfEnd, grain, bridgeText });
  }, [project.id, req, schema, profiling, existing, pit, asOfStart, asOfEnd, grain, bridgeText]);
  const bridges = bridgeText.split("\n").map((l) => l.trim()).filter(Boolean);
  const businessVault = pit || bridges.length > 0;
  const pitIncomplete = businessVault && (!asOfStart || !asOfEnd || asOfStart >= asOfEnd);
  const active = project.runs.find((r) => r.status === "running");
  // C55: the start is built once per render from what the project lists now — the selects show it,
  // the confirmation lists it, the request sends it. A choice whose file or run is gone is no choice.
  const listed = (name: string, among: { name: string }[]) => (among.some((f) => f.name === name) ? name : "");
  const chosen = {
    requirements: listed(req, requirements), schema: listed(schema, schemas), profiling: listed(profiling, profilings),
    existing: finished.some((r) => r.id === existing) ? existing : "",
  };
  const [confirming, setConfirming] = useState(false);
  const nameWarnings = inputNameWarnings(project.files, chosen.requirements, [chosen.schema, chosen.profiling]);
  // WP113 (C3): the project's settings — the start form's platform follows the stored default.
  const [view, setView] = useState<ProjectSettingsView | null>(null);
  const [draft, setDraft] = useState({ target_platform: "", primary_model: "", heavy_model: "", anthropic_base_url: "" });
  const [savedNote, setSavedNote] = useState<string | null>(null);
  // WP114: the naming profile's seven fields; the house style unless the project pins another.
  const [naming, setNaming] = useState<NamingProfile>(DEFAULT_NAMING);
  const namingIsDefault = (Object.keys(DEFAULT_NAMING) as (keyof NamingProfile)[]).every((k) => naming[k] === DEFAULT_NAMING[k]);
  // C59 (ADR-0022): the project's runs track deliveries — off unless pinned here.
  const [trackDeliveries, setTrackDeliveries] = useState(false);
  useEffect(() => {
    let live = true;
    api.settings(project.id).then((v) => {
      if (!live) return;
      setView(v);
      setDraft({
        target_platform: v.settings.target_platform ?? "", primary_model: v.settings.primary_model ?? "",
        heavy_model: v.settings.heavy_model ?? "", anthropic_base_url: v.settings.anthropic_base_url ?? "",
      });
      setPlatform(v.effective.target_platform);
      setNaming(v.settings.naming ?? DEFAULT_NAMING);
      setTrackDeliveries(v.settings.track_deliveries === true);
    }).catch((e) => { if (live) setError(e instanceof ApiError ? e.detail : String(e)); });
    return () => { live = false; };
  }, [project.id]);

  async function saveSettings() {
    setError(null); setSavedNote(null);
    try {
      const v = await api.saveSettings(project.id, {
        target_platform: (draft.target_platform || null) as Platform | null,
        primary_model: draft.primary_model || null, heavy_model: draft.heavy_model || null,
        anthropic_base_url: draft.anthropic_base_url || null,
        naming: namingIsDefault ? null : naming,
        track_deliveries: trackDeliveries ? true : null,
      });
      setView(v); setPlatform(v.effective.target_platform); setSavedNote("saved — the next run takes these");
    } catch (e) {
      setError(e instanceof ApiError ? e.detail : String(e));
    }
  }

  // C50: an input a run has read is not replaced — the API refuses (409) and names a free name;
  // the text read from the file is kept so that one press stores it there.
  async function store(kind: ProjectFile["kind"], name: string, content: string) {
    setError(null); setKept(null);
    try {
      await api.addFile(project.id, kind, name, content);
      onChanged();
      if (kind === "requirements" && !req) setReq(name);
      if (kind === "schema" && !schema) setSchema(name);
    } catch (e) {
      if (e instanceof ApiError && e.inUse) setKept({ kind, content, ...e.inUse });
      else setError(e instanceof ApiError ? e.detail : String(e));
    }
  }

  async function upload(kind: ProjectFile["kind"], file: File) {
    await store(kind, file.name, await file.text());
  }

  // WP112 (C2): deleting asks first; the API keeps what another run depends on and the 409 says why.
  async function remove(what: string, action: () => Promise<unknown>, after: () => void) {
    if (!window.confirm(`Delete ${what}? This cannot be undone.`)) return;
    setError(null);
    try {
      await action();
      after();
    } catch (e) {
      setError(e instanceof ApiError ? e.detail : String(e));
    }
  }

  async function start() {
    setError(null);
    try {
      const run = await api.startRun(project.id, {
        requirements: chosen.requirements, schema: chosen.schema || null, existing_run: chosen.existing || null,
        profiling: chosen.profiling || null, target_platform: platform,
        ...(businessVault ? { pit, bridges, as_of_start: asOfStart, as_of_end: asOfEnd, as_of_grain: grain } : {}),
      });
      onChanged();
      onOpenRun(run.id);
    } catch (e) {
      setConfirming(false);
      setError(e instanceof ApiError ? e.detail : String(e));
    }
  }

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Section title="Project">
        <KV rows={[["Name", project.name], ["Id", <code key="id" className="font-mono text-xs">{project.id}</code>], ["Created", project.created], ["Runs", String(project.runs.length)]]} />
        <div className="mt-3">
          <Button kind="danger" disabled={busy}
            onClick={() => void remove(`project ${project.name} with its inputs and runs`, () => api.deleteProject(project.id), () => { forgetStart(project.id); onDeleted(); })}
            title="Refused while a run is running or paused, or while another project's run extends one of this project's runs">
            delete project
          </Button>
        </div>
      </Section>
      <Section title="Settings" aside={view ? <Pill tone={view.environment.anthropic_api_key_set ? "ok" : "warn"}>API key: {view.environment.anthropic_api_key_set ? "set" : "not set"}</Pill> : null}>
        {/* C84: every control keeps to its cell — a select or input wider than its column lay over its neighbour (measured: 6 pairs at 1500 px, 11 at 700 px). */}
        <div className="grid gap-3 text-sm sm:grid-cols-2">
          <label className="grid min-w-0 gap-1">
            <span className="text-xs text-ink-faint">default target platform</span>
            <select aria-label="default target platform" value={draft.target_platform} onChange={(e) => setDraft({ ...draft, target_platform: e.target.value })} className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5">
              <option value="">environment ({view?.environment.llm_provider ?? "…"}: postgres)</option>
              {PLATFORMS.map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </label>
          <label className="grid min-w-0 gap-1">
            <span className="text-xs text-ink-faint">anthropic base URL</span>
            <input aria-label="anthropic base URL" value={draft.anthropic_base_url} placeholder={view?.environment.anthropic_base_url ?? "the SDK's default"}
              onChange={(e) => setDraft({ ...draft, anthropic_base_url: e.target.value })} className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5 font-mono text-xs" />
          </label>
          <label className="grid min-w-0 gap-1">
            <span className="text-xs text-ink-faint">primary model</span>
            <input aria-label="primary model" value={draft.primary_model || view?.effective.primary_model || ""} placeholder={view?.environment.primary_model}
              onChange={(e) => setDraft({ ...draft, primary_model: e.target.value })} className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5 font-mono text-xs" />
          </label>
          <label className="grid min-w-0 gap-1">
            <span className="text-xs text-ink-faint">heavy model (the modeler)</span>
            <input aria-label="heavy model" value={draft.heavy_model || view?.effective.heavy_model || ""} placeholder={view?.environment.heavy_model}
              onChange={(e) => setDraft({ ...draft, heavy_model: e.target.value })} className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5 font-mono text-xs" />
          </label>
        </div>
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-xs text-ink-faint">naming profile {namingIsDefault ? "(house style)" : "(pinned)"} — the technical names the generator writes; an extension keeps its vault's</summary>
          <div className="mt-2 grid gap-3 sm:grid-cols-4">
            {([["staging prefix", "staging_prefix"], ["hash key suffix", "hashkey_suffix"], ["hashdiff suffix", "hashdiff_suffix"],
               ["load datetime column", "load_datetime"], ["record source column", "record_source"], ["applied dts column", "applied_dts"]] as const).map(([label, key]) => (
              <label key={key} className="grid min-w-0 gap-1">
                <span className="text-xs text-ink-faint">{label}</span>
                <input aria-label={label} value={naming[key]} onChange={(e) => setNaming({ ...naming, [key]: e.target.value })}
                  className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5 font-mono text-xs" />
              </label>
            ))}
            <label className="grid min-w-0 gap-1">
              <span className="text-xs text-ink-faint">technical case</span>
              <select aria-label="technical case" value={naming.technical_case} onChange={(e) => setNaming({ ...naming, technical_case: e.target.value as "upper" | "lower" })}
                className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5">
                <option value="upper">upper</option>
                <option value="lower">lower</option>
              </select>
            </label>
          </div>
        </details>
        <label className="mt-3 flex items-start gap-2 text-sm">
          <input type="checkbox" aria-label="track deliveries" checked={trackDeliveries} onChange={(e) => setTrackDeliveries(e.target.checked)} className="mt-0.5" />
          <span>
            track deliveries
            <span className="block text-xs text-ink-faint">a tracking table per satellite and a last-seen view per hub or link: which load delivered which key. A key missing from a load is a deleted key only where the source delivers in full. Unchecked, a run still tracks when it extends a run that did.</span>
          </span>
        </label>
        <div className="mt-3 flex items-center gap-3">
          <Button kind="add" onClick={() => void saveSettings()} disabled={busy}>save settings</Button>
          <span className="text-xs text-ink-faint">{savedNote ?? `route: ${view?.environment.route ?? view?.environment.llm_provider ?? "…"} — secrets stay in .env; every run records these and its CLI equivalent carries them`}</span>
        </div>
      </Section>
      <SourceSection projectId={project.id} files={project.files} onChanged={onChanged} busy={busy}
        onProduced={(f) => { if (f.kind === "schema") setSchema(f.name); if (f.kind === "profiling") setProfiling(f.name); }} />
      <Section title="Inputs">
        <ErrorNote error={error} />
        <ul className="mt-2 divide-y divide-line text-sm">
          {project.files.length === 0 ? <li><Empty>no inputs yet — attach a requirements document and, for grounding, the declared source schema</Empty></li> : null}
          {project.files.map((f) => (
            <li key={f.name} className="flex items-center justify-between py-1.5">
              <span className="font-mono text-xs">{f.name}</span>
              <span className="flex items-center gap-2 text-xs text-ink-faint"><Pill>{f.kind}</Pill>{formatBytes(f.bytes)}
                <Button kind="danger" size="sm" ariaLabel={`delete file ${f.name}`} title="Kept while a run has read it"
                  onClick={() => void remove(`input ${f.name}`, () => api.deleteFile(project.id, f.name), onChanged)}>delete</Button>
              </span>
            </li>
          ))}
        </ul>
        <div className="mt-3 flex flex-wrap gap-3">
          {(["requirements", "schema", "profiling"] as const).map((kind) => (
            <FileButton key={kind} accept={ACCEPT[kind]} ariaLabel={`attach ${kind}`} onFile={(f) => void upload(kind, f)}>attach {kind}</FileButton>
          ))}
        </div>
        {kept ? (
          <div role="alert" aria-label="the input is kept" className="mt-3 rounded-md border border-warn/50 bg-warn/10 px-3 py-2 text-sm">
            <p><span className="font-mono text-xs">{kept.name}</span> is kept: {kept.readers.length === 1 ? "run" : "runs"} <span className="font-mono text-xs">{kept.readers.join(", ")}</span> read it, and {kept.readers.length === 1 ? "its" : "their"} record names it. Nothing was replaced.</p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Button kind="add" onClick={() => void store(kept.kind, kept.free_name, kept.content)}>attach as {kept.free_name}</Button>
              <Button kind="ghost" onClick={() => setKept(null)}>leave it</Button>
            </div>
          </div>
        ) : null}
        <p className="mt-2 text-xs text-ink-faint">A schema is validated by the house loader on upload and refused with its message. An input a run has read is not replaced — the file is offered another name. PDF requirements go through the CLI.</p>
      </Section>
      <Section title="Start a run" aside={active ? <Pill tone="info">a run is active</Pill> : null}>
        {/* C55: each select keeps to its cell — in three narrow columns they overlapped and a long file name lay under its neighbour. */}
        <div className="grid gap-3 text-sm sm:grid-cols-2">
          <label className="grid min-w-0 gap-1 sm:col-span-2">
            <span className="text-xs text-ink-faint">requirements</span>
            <select aria-label="requirements" value={chosen.requirements} onChange={(e) => setReq(e.target.value)} className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5">
              <option value="">—</option>
              {requirements.map((f) => <option key={f.name} value={f.name}>{f.name}</option>)}
            </select>
          </label>
          <label className="grid min-w-0 gap-1">
            <span className="text-xs text-ink-faint">source schema (grounding)</span>
            <select aria-label="source schema (grounding)" value={chosen.schema} onChange={(e) => setSchema(e.target.value)} className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5">
              <option value="">none</option>
              {schemas.map((f) => <option key={f.name} value={f.name}>{f.name}</option>)}
            </select>
          </label>
          <label className="grid min-w-0 gap-1">
            <span className="text-xs text-ink-faint">profiling evidence (optional)</span>
            <select aria-label="profiling" value={chosen.profiling} onChange={(e) => setProfiling(e.target.value)} className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5" disabled={profilings.length === 0}>
              <option value="">none</option>
              {profilings.map((f) => <option key={f.name} value={f.name}>{f.name}</option>)}
            </select>
          </label>
          <label className="grid min-w-0 gap-1">
            <span className="text-xs text-ink-faint">extend an earlier run (brownfield)</span>
            <select aria-label="extend an earlier run (brownfield)" value={chosen.existing} onChange={(e) => setExisting(e.target.value)} className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5" disabled={finished.length === 0}>
              <option value="">greenfield</option>
              {finished.map((r) => <option key={r.id} value={r.id}>{stamp(r)}</option>)}
            </select>
          </label>
          <label className="grid min-w-0 gap-1">
            <span className="text-xs text-ink-faint">target platform</span>
            <select aria-label="target platform" value={platform} onChange={(e) => setPlatform(e.target.value as Platform)} className="w-full min-w-0 rounded-md border border-line bg-pane-2 px-2 py-1.5">
              {PLATFORMS.map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </label>
        </div>
        <div className="mt-3 grid gap-2 text-sm">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={pit} onChange={(e) => setPit(e.target.checked)} />
            <span>point-in-time tables (Business Vault) — one per hub with two or more satellites, over a bounded spine</span>
          </label>
          <label className="grid gap-1">
            <span className="text-xs text-ink-faint">bridges (Business Vault) — one path per line, hub,link,hub[,link,hub…]; a role as hub:role; the CLI's --bridge</span>
            <textarea value={bridgeText} onChange={(e) => setBridgeText(e.target.value)} rows={2} placeholder="hub_customer,link_account_customer,hub_account" className="rounded-md border border-line bg-pane-2 px-2 py-1.5 font-mono text-xs" />
          </label>
          {businessVault ? (
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="grid gap-1">
                <span className="text-xs text-ink-faint">as-of start (inclusive)</span>
                <input type="date" value={asOfStart} onChange={(e) => setAsOfStart(e.target.value)} className="rounded-md border border-line bg-pane-2 px-2 py-1.5" />
              </label>
              <label className="grid gap-1">
                <span className="text-xs text-ink-faint">as-of end (exclusive)</span>
                <input type="date" value={asOfEnd} onChange={(e) => setAsOfEnd(e.target.value)} className="rounded-md border border-line bg-pane-2 px-2 py-1.5" />
              </label>
              <label className="grid gap-1">
                <span className="text-xs text-ink-faint">grain</span>
                <select value={grain} onChange={(e) => setGrain(e.target.value as "day" | "month")} className="rounded-md border border-line bg-pane-2 px-2 py-1.5">
                  <option value="day">day</option>
                  <option value="month">month</option>
                </select>
              </label>
              {pitIncomplete ? <p className="text-xs text-ink-faint sm:col-span-3">A PIT or a bridge needs both dates, start before end — the CLI's --as-of-start and --as-of-end.</p> : null}
            </div>
          ) : null}
        </div>
        {confirming ? (
          <div role="group" aria-label="the run's inputs" className="mt-3 rounded-md border border-line bg-pane-2 p-3">
            <p className="mb-2 text-xs text-ink-faint">This run will read — check it before the models are called; the run pauses at the human checkpoint:</p>
            <KV rows={[
              ["requirements", <code key="r" className="font-mono text-xs">{chosen.requirements}</code>],
              ["source schema", chosen.schema ? <code key="s" className="font-mono text-xs">{chosen.schema}</code> : <Pill key="s" tone="warn">none — the run is ungrounded</Pill>],
              ["profiling evidence", chosen.profiling ? <code key="p" className="font-mono text-xs">{chosen.profiling}</code> : "none"],
              ["extends", chosen.existing ? <code key="e" className="font-mono text-xs">{stamp({ id: chosen.existing })}</code> : "nothing — greenfield"],
              ["target platform", platform],
              ...(businessVault ? [["Business Vault", `${[pit ? "PIT" : "", bridges.length ? `${bridges.length} bridge path(s)` : ""].filter(Boolean).join(", ")} — ${asOfStart} to ${asOfEnd} by ${grain}`] as [string, string]] : []),
            ]} />
            {nameWarnings.map((w) => <p key={w} role="alert" className="mt-2 text-xs text-warn">{w}</p>)}
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <Button onClick={() => void start()} disabled={!chosen.requirements || busy || Boolean(active) || pitIncomplete}>Start the run</Button>
              <Button kind="ghost" onClick={() => setConfirming(false)}>change the inputs</Button>
            </div>
          </div>
        ) : (
          <div className="mt-3 flex items-center gap-3">
            <Button onClick={() => { setError(null); setConfirming(true); }} disabled={!chosen.requirements || busy || Boolean(active) || pitIncomplete}>Run the generator</Button>
            <span className="text-xs text-ink-faint">shows what the run will read and asks once — then it calls the models</span>
          </div>
        )}
      </Section>
      <Section title="Run history">
        {project.runs.length === 0 ? <Empty>no runs yet</Empty> : (
          <ul className="divide-y divide-line text-sm">
            {project.runs.map((r) => (
              <li key={r.id} className="flex items-center gap-2">
                <Button kind="danger" size="sm" ariaLabel={`delete run ${stamp(r)}`}
                  disabled={r.status === "running" || r.status === "paused"}
                  title={r.status === "running" ? "cancel first" : r.status === "paused" ? "decide or discard first" : "Kept while another run extends it"}
                  onClick={() => void remove(`run ${stamp(r)}`, () => api.deleteRun(r.id), () => { onRunDeleted?.(r.id); onChanged(); })}>delete</Button>
                <button type="button" onClick={() => onOpenRun(r.id)} className="flex w-full items-center justify-between gap-3 py-2 text-left hover:bg-pane-2">
                  <span className="flex items-center gap-2"><Dot status={r.status} /><span className="font-mono text-xs">{stamp(r)}</span></span>
                  <span className="flex items-center gap-2 text-xs text-ink-faint">
                    {r.existing_run ? <Pill tone="info">brownfield</Pill> : null}
                    {r.schema ? <Pill>grounded</Pill> : null}
                    <Pill tone={r.status === "finished" ? "ok" : r.status === "paused" ? "warn" : r.status === "running" ? "info" : r.status === "discarded" ? "line" : "bad"}>{r.status}</Pill>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}

export function stamp(r: RunSummary | { id: string }): string {
  return r.id.split(":")[1] ?? r.id;
}
