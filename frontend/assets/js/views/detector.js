// AI detector view wrapper.
import { renderAnalysis } from "./analysis.js";

export function renderDetector(root, ctx) {
  return renderAnalysis(root, ctx, { deep: false });
}
