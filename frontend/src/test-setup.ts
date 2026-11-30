import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Without vitest globals, Testing Library does not register its own cleanup.
afterEach(cleanup);
// C83: the start form keeps its choices in the tab's session storage — one test's are not the next one's.
afterEach(() => window.sessionStorage.clear());
