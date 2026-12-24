// Deep scan view wrapper.
import { renderAnalysis } from "./analysis.js";

export function renderDeepScan(root, ctx) {
  return renderAnalysis(root, ctx, { deep: true });
}
