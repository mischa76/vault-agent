import { describe, expect, it } from "vitest";
import { deriveStrip, deriveUsage, eventLine, filterEvents, inputNameWarnings } from "./derive";
import type { GraphNode, ProjectFile, TraceEvent } from "./types";

const NODES: GraphNode[] = [
  { id: "orchestrator", tool_name: null }, { id: "requirements_parser", tool_name: "emit_requirements" },
  { id: "business_key_identifier", tool_name: "emit_business_keys" }, { id: "dv2_modeler", tool_name: "emit_dv_model" },
  { id: "validator", tool_name: null }, { id: "human_checkpoint", tool_name: null }, { id: "adr_author", tool_name: null },
];
const call = (tool: string, attempt = 1, extra: Partial<TraceEvent> = {}): TraceEvent => ({
  ts: "2026-10-11T10:00:00+00:00", kind: "llm_call", tool_name: tool, model: "claude-sonnet-5-5", client: "AsyncAnthropic",
  attempt, stop_reason: "tool_use", input_tokens: 100, output_tokens: 10, cache_read_tokens: 40, cache_write_tokens: 0,
  error: null, payload: null, ...extra,
});
const route: TraceEvent = { ...call(""), kind: "llm_route", payload: { provider: "anthropic" } };

describe("deriveStrip", () => {
  it("marks earlier nodes done, the latest active and the rest pending while running", () => {
    const strip = deriveStrip(NODES, [route, call("emit_requirements"), call("emit_business_keys")], "running");
    expect(strip.map((s) => s.state)).toEqual(["done", "done", "active", "pending", "pending", "pending", "pending"]);
    expect(strip[0]!.inferred).toBe(true);
    expect(strip[1]!.inferred).toBe(false);
  });
  it("counts attempts from the modeler's retries", () => {
    const strip = deriveStrip(NODES, [call("emit_dv_model", 1), call("emit_dv_model", 2), call("emit_dv_model", 3)], "running");
    expect(strip[3]).toMatchObject({ state: "active", calls: 3, attempts: 3 });
  });
  it("closes everything before the human checkpoint when paused, and everything when finished", () => {
    const paused = deriveStrip(NODES, [call("emit_dv_model")], "paused");
    expect(paused.map((s) => s.state)).toEqual(["done", "done", "done", "done", "done", "active", "pending"]);
    expect(deriveStrip(NODES, [], "finished").every((s) => s.state === "done")).toBe(true);
  });
  it("closes an interrupted run up to its latest node and leaves the rest pending", () => {
    const strip = deriveStrip(NODES, [route, call("emit_requirements")], "interrupted");
    expect(strip.map((s) => s.state)).toEqual(["done", "done", "pending", "pending", "pending", "pending", "pending"]);
  });
  it("shows the orchestrator active on the route event alone", () => {
    expect(deriveStrip(NODES, [route], "running")[0]!.state).toBe("active");
  });
});

describe("deriveUsage", () => {
  it("sums tokens over calls only and lists the models", () => {
    const u = deriveUsage([route, call("emit_requirements"), call("emit_dv_model", 1, { model: "claude-opus-5-5" }),
      { ...call("emit_dv_model"), kind: "llm_error", error: "truncated" }, { ...call("emit_dv_model"), kind: "backstop" }]);
    expect(u).toMatchObject({ calls: 2, input: 200, output: 20, cacheRead: 80, errors: 1, backstops: 1 });
    expect(u.models).toEqual(["claude-opus-5-5", "claude-sonnet-5-5"]);
  });
});

describe("eventLine and filterEvents", () => {
  it("renders a syslog-style line per kind", () => {
    expect(eventLine(call("emit_requirements")).text).toContain("emit_requirements attempt 1 claude-sonnet-5-5 in=100 out=10 cached=40");
    expect(eventLine({ ...call("x"), kind: "llm_error", error: "boom" })).toMatchObject({ level: "error", text: "x attempt 1: boom" });
    expect(eventLine(route).text).toBe("route provider=anthropic");
  });
  it("filters by kind, tool and text", () => {
    const events = [route, call("emit_requirements"), call("emit_dv_model")];
    expect(filterEvents(events, { kinds: new Set(["llm_call"]), tool: null, text: "" })).toHaveLength(2);
    expect(filterEvents(events, { kinds: new Set(["llm_call"]), tool: "emit_dv_model", text: "" })).toHaveLength(1);
    expect(filterEvents(events, { kinds: new Set(["llm_call", "llm_route"]), tool: null, text: "llm_route" })).toHaveLength(1);
  });
});

// C55: a run started with one domain's requirements and another's schema — the names said so.
describe("inputNameWarnings (C55)", () => {
  const f = (kind: ProjectFile["kind"], name: string): ProjectFile => ({ kind, name, bytes: 1 });
  const files = [
    f("requirements", "person_requirements.md"), f("requirements", "hr_requirements.md"),
    f("requirements", "production_requirements.md"),
    f("schema", "source_schema.yml"), f("profiling", "profiling.yml"),
    f("schema", "production_source_schema.yml"), f("profiling", "production_profiling.yml"),
  ];
  it("names a schema and a profile that are named like another requirements document", () => {
    expect(inputNameWarnings(files, "hr_requirements.md", ["production_source_schema.yml", "production_profiling.yml"])).toEqual([
      "production_source_schema.yml is named like production_requirements.md, not like the selected hr_requirements.md",
      "production_profiling.yml is named like production_requirements.md, not like the selected hr_requirements.md",
    ]);
  });
  it("names a file of the same kind that is named like the requirements document", () => {
    expect(inputNameWarnings(files, "production_requirements.md", ["source_schema.yml", null])).toEqual([
      "source_schema.yml is selected, while production_source_schema.yml is named like production_requirements.md",
    ]);
  });
  it("says nothing where the names agree, or where no other file carries either prefix", () => {
    expect(inputNameWarnings(files, "production_requirements.md", ["production_source_schema.yml", "production_profiling.yml"])).toEqual([]);
    expect(inputNameWarnings(files, "hr_requirements.md", ["source_schema.yml", "profiling.yml"])).toEqual([]);
    expect(inputNameWarnings(files, "hr_requirements.md", [null, null])).toEqual([]);
    expect(inputNameWarnings(files, "", ["production_source_schema.yml"])).toEqual([]);
  });
  it("is silent on five of a six-start chain and speaks on the one start with a foreign document", () => {
    // The project's files in the order they were added; each start sees the list up to its files.
    const order = [
      f("requirements", "person_requirements.md"), f("requirements", "hr_requirements.md"),
      f("requirements", "production_requirements.md"), f("requirements", "purchasing_requirements.md"),
      f("requirements", "sales_requirements.md"), f("schema", "source_schema.yml"), f("profiling", "profiling.yml"),
      f("schema", "production_source_schema.yml"), f("profiling", "production_profiling.yml"),
      f("schema", "purchasing_source_schema.yml"), f("profiling", "purchasing_profiling.yml"),
      f("schema", "sales_source_schema.yml"), f("profiling", "sales_profiling.yml"),
    ];
    const starts: [string, string, string, number][] = [
      ["person_requirements.md", "source_schema.yml", "profiling.yml", 0],
      ["hr_requirements.md", "source_schema.yml", "profiling.yml", 0],
      ["hr_requirements.md", "production_source_schema.yml", "production_profiling.yml", 2],
      ["production_requirements.md", "production_source_schema.yml", "production_profiling.yml", 0],
      ["purchasing_requirements.md", "purchasing_source_schema.yml", "purchasing_profiling.yml", 0],
      ["sales_requirements.md", "sales_source_schema.yml", "sales_profiling.yml", 0],
    ];
    for (const [req, schema, profiling, lines] of starts) {
      const seen = order.slice(0, order.findIndex((x) => x.name === profiling) + 1);
      expect(inputNameWarnings(seen, req, [schema, profiling]), req).toHaveLength(lines);
    }
  });
});
