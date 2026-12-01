// Undo last change (system review 2026-11-28, W2-08 step 6). Each field edit is one step on a stack kept beside the
// session-changes log (sessionChanges holds each field's saved value; this holds the value before each edit).
// Typing in one box is one step until you leave the box. Only fields that are still unsaved can be undone, so after
// Save Changes (or a revert) there is nothing to undo; the per-field Undo in the change log still resets to the
// saved value.
const UNDO_LIMIT = 50;
const undoSteps = [];
let undoing = false;

// editValue() calls this before it records a new value; priorStorage is the field's value just before the edit.
export function noteFieldUndo(rowIndex, priorStorage) {
  if (undoing) return;
  const last = undoSteps[undoSteps.length - 1];
  if (last && last.row_index === rowIndex && !last.closed) return;
  undoSteps.push({ row_index: rowIndex, prior: String(priorStorage ?? ""), closed: false });
  if (undoSteps.length > UNDO_LIMIT) undoSteps.shift();
}
// finishEdit() (leaving the box) closes the step, so the next edit of the same field is a step of its own.
export function closeFieldUndo(rowIndex) {
  const last = undoSteps[undoSteps.length - 1];
  if (last && last.row_index === rowIndex) last.closed = true;
}
const undoable = (s) => typeof dirty !== "undefined" && dirty.has(s.row_index);
export function canUndoLastChange() {
  return undoSteps.some(undoable);
}
export function undoLastChange() {
  while (undoSteps.length) {
    const step = undoSteps.pop();
    if (!undoable(step)) continue;
    const row = (rows || []).find((r) => r.row_index === step.row_index);
    if (!row) continue;
    undoing = true;
    try { editValue(step.row_index, step.prior, null); } finally { undoing = false; }
    showMessage("Undid the change to " + humanLabel(row.label, row) + ".");
    renderMain();
    if (typeof renderSteps === "function") renderSteps();
    return true;
  }
  showMessage("Nothing to undo: no field has changed since the last save.");
  updateUndoButton();
  return false;
}
export function updateUndoButton() {
  const b = typeof document !== "undefined" && document.getElementById ? document.getElementById("undoLastBtn") : null;
  if (b) b.disabled = !canUndoLastChange();
}
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { undoLastChange });
