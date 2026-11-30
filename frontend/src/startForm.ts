// C83: the start form's choices, kept per project for the tab's session. The form is built anew
// whenever the Project perspective is shown — after a run was opened, after another perspective —
// and held the first requirements document, the first schema and no profile, whatever had been
// chosen. Session storage: the choices survive a reload, belong to this tab, and end with it; a
// choice is a name and is checked against what the project lists when it is read (`Project.tsx`).
// The target platform is not kept here — it follows the project's settings.
export interface StartChoices {
  req: string; schema: string; profiling: string; existing: string;
  pit: boolean; asOfStart: string; asOfEnd: string; grain: "day" | "month"; bridgeText: string;
}

const key = (projectId: string) => `vault-agent:start-form:${projectId}`;
const text = (v: unknown): string | undefined => (typeof v === "string" ? v : undefined);

/** What was chosen last for this project — nothing where the storage is empty, blocked or holds
 *  something else; a field of another type is no choice. */
export function recallStart(projectId: string): Partial<StartChoices> {
  try {
    const raw: unknown = JSON.parse(window.sessionStorage.getItem(key(projectId)) ?? "null");
    if (typeof raw !== "object" || raw === null || Array.isArray(raw)) return {};
    const r = raw as Record<string, unknown>;
    return {
      req: text(r.req), schema: text(r.schema), profiling: text(r.profiling), existing: text(r.existing),
      pit: typeof r.pit === "boolean" ? r.pit : undefined,
      asOfStart: text(r.asOfStart), asOfEnd: text(r.asOfEnd),
      grain: r.grain === "day" || r.grain === "month" ? r.grain : undefined, bridgeText: text(r.bridgeText),
    };
  } catch {
    return {};
  }
}

export function rememberStart(projectId: string, choices: StartChoices): void {
  try {
    window.sessionStorage.setItem(key(projectId), JSON.stringify(choices));
  } catch {
    // a blocked or full storage: the form works, it only forgets
  }
}

export function forgetStart(projectId: string): void {
  try {
    window.sessionStorage.removeItem(key(projectId));
  } catch {
    // as above
  }
}
