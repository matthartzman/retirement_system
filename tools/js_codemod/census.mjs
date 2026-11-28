#!/usr/bin/env node
// Census tool for the dashboard.js module-conversion plan (documentation/archive/superpowers/plans/
// 2026-08-06-dashboard-js-ast-module-conversion.md). Read-only: never modifies source.
// Usage: node tools/js_codemod/census.mjs [--out <path>]
//
// v2 (2026-08-06): the original design assumed top-level functions are only
// ever CALLED externally (safe for a one-time Object.assign value copy) and
// top-level variables are only ever READ externally (safe for a get-only
// accessor). A first run found that's false: dashboard_source_truth_banners.js
// and dashboard_batch_assumption_edit.js reassign `renderMain`/`showStepHelp`
// as a decorator-chain monkey-patch (already-converted ES modules CAN write a
// classic script's top-level `let`/function bindings -- they share the same
// global declarative environment, same as another classic script would), and
// several already-converted leaf modules WRITE (not just read) many of
// dashboard.js's top-level state variables (buildOverlay*, activeStep, etc.).
// So this census now explicitly separates "ever externally reassigned" from
// "only ever called/read" for both functions and variables, since those two
// groups need different bridge shapes (see convert_dashboard.mjs).
//
// v3 (2026-08-06): also reports const_variables. Two of the externally-
// referenced variables (ACRONYM_DEFINITIONS, DEFAULT_TRAVEL_TYPES) are
// `const` -- their CONTENTS are mutated externally (e.g. `.push(...)`, a
// legal "read" of the outer const binding), but the binding itself can never
// be reassigned. The codemod must not generate a setter for these, or the
// generated bridge contains a `name = v` inside a const's enclosing scope --
// syntactically legal, but a guaranteed runtime TypeError if that setter is
// ever actually invoked.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import jscodeshift from "jscodeshift";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..", "..");
const j = jscodeshift.withParser("babel");

const DASHBOARD_PATH = path.join(ROOT, "frontend", "js", "dashboard.js");
const JS_DIR = path.join(ROOT, "frontend", "js");
const INDEX_HTML_PATH = path.join(ROOT, "frontend", "index.html");

function collectTopLevelDeclarations(source) {
  const root = j(source);
  const functions = new Set();
  const variables = new Set();
  const constVariables = new Set();

  // The codemod wraps each top-level statement in `export ...`
  // (ExportNamedDeclaration) once conversion has run. Unwrap it so this
  // census keeps working correctly whether it's run pre-conversion (bare
  // FunctionDeclaration/VariableDeclaration) or post-conversion (already
  // export-wrapped) -- Task 6's design intends this tool to stay runnable
  // going forward, to regenerate the bridge as new functions get added.
  function unwrap(stmt) {
    return stmt.type === "ExportNamedDeclaration" && stmt.declaration ? stmt.declaration : stmt;
  }

  root.find(j.Program).forEach((programPath) => {
    for (const rawStmt of programPath.node.body) {
      const stmt = unwrap(rawStmt);
      if (stmt.type === "FunctionDeclaration" && stmt.id) {
        functions.add(stmt.id.name);
      } else if (stmt.type === "VariableDeclaration") {
        for (const decl of stmt.declarations) {
          if (decl.id.type === "Identifier") {
            // A `let name = function(){}` produced by a prior codemod run
            // for a reassigned function is still a function, not a plain
            // state variable -- classify it by its initializer, not its
            // declaration keyword, so re-running census after conversion
            // doesn't misclassify renderMain/showStepHelp as variables.
            if (
              decl.init &&
              (decl.init.type === "FunctionExpression" || decl.init.type === "ArrowFunctionExpression")
            ) {
              functions.add(decl.id.name);
              continue;
            }
            variables.add(decl.id.name);
            // const bindings can never be reassigned (a runtime TypeError,
            // "Assignment to constant variable", if attempted) -- these get a
            // get-only accessor below, never a setter, regardless of whether
            // some other file mutates their CONTENTS (e.g. ACRONYM_DEFINITIONS.x
            // = ... or DEFAULT_TRAVEL_TYPES.push(...), which is legal for const
            // and shows up as a "read" reference, not an "assign" one, since
            // the identifier itself is never the direct assignment target).
            if (stmt.kind === "const") constVariables.add(decl.id.name);
          }
        }
      }
    }
  });

  return {
    functions: [...functions].sort(),
    variables: [...variables].sort(),
    constVariables: [...constVariables].sort(),
  };
}

function findExternalReferences(names, source, fileLabel) {
  const nameSet = new Set(names);
  const root = j(source);
  const refs = [];

  root.find(j.Identifier).forEach((idPath) => {
    const name = idPath.node.name;
    if (!nameSet.has(name)) return;

    const parent = idPath.parent.node;
    if (
      (parent.type === "FunctionDeclaration" && parent.id === idPath.node) ||
      (parent.type === "VariableDeclarator" && parent.id === idPath.node) ||
      (parent.type === "MemberExpression" && parent.property === idPath.node && !parent.computed) ||
      (parent.type === "Property" && parent.key === idPath.node && !parent.computed) ||
      (parent.type === "FunctionDeclaration" && parent.params.includes(idPath.node))
    ) {
      return;
    }

    let kind = "read";
    if (parent.type === "CallExpression" && parent.callee === idPath.node) kind = "call";
    if (parent.type === "AssignmentExpression" && parent.left === idPath.node) kind = "assign";

    let scope = "top-level";
    let up = idPath.parent;
    while (up) {
      if (
        up.node.type === "FunctionDeclaration" ||
        up.node.type === "FunctionExpression" ||
        up.node.type === "ArrowFunctionExpression"
      ) {
        scope = "inside-function";
        break;
      }
      up = up.parent;
    }

    refs.push({ name, file: fileLabel, kind, scope });
  });

  return refs;
}

// v4 (2026-08-06): a hand-caught real bug (ytdTxColsCollapsed's startup
// freeze fix, see documentation/archive/superpowers/plans/2026-08-06-dashboard-js-domain-
// module-split-SCOPE.md's follow-up) showed a whole class this census
// missed: top-level variables assigned from INLINE HTML EVENT-HANDLER
// ATTRIBUTES embedded in a rendered template literal
// (onclick="ytdTxColsCollapsed=!ytdTxColsCollapsed;renderMain()"). These
// execute in the BROWSER's global scope when the user clicks, not in
// dashboard.js's own module lexical scope -- functionally an external write,
// even though the string text lives inside dashboard.js's own source. The
// AST walk above only sees real JS identifiers in the file's own syntax tree;
// an inline handler is opaque string content to it. This scans for
// on<event>="..." attribute text (including in dashboard.js's own source,
// unlike findExternalReferences which is only run against OTHER files) and
// re-parses each handler's text as its own tiny JS snippet to find real
// assignment/update targets.
const HANDLER_ATTR_RE = /\bon(?:click|change|input|focus|blur|keydown|keyup|submit)\s*=\s*"((?:[^"\\]|\\.)*)"/g;

function findInlineHtmlHandlerAssignments(names, source, fileLabel) {
  const nameSet = new Set(names);
  const refs = [];
  const re = new RegExp(HANDLER_ATTR_RE);
  let m;
  while ((m = re.exec(source))) {
    const handlerText = m[1].replace(/\\"/g, '"');
    // Skip snippets that still contain template-literal interpolation syntax
    // (${...}) -- not valid standalone JS once extracted. Verified in this
    // codebase these are always call arguments (e.g. deleteYtdTxn(${i})),
    // never assignment targets, so skipping loses nothing real.
    if (handlerText.includes("${")) continue;
    let ast;
    try {
      ast = j(handlerText);
    } catch (_e) {
      continue; // not standalone-parseable as JS; skip rather than guess
    }
    ast.find(j.AssignmentExpression).forEach((p) => {
      const left = p.node.left;
      if (left.type === "Identifier" && nameSet.has(left.name)) {
        refs.push({ name: left.name, file: fileLabel, kind: "assign", scope: "inline-html-handler" });
      }
    });
    ast.find(j.UpdateExpression).forEach((p) => {
      const arg = p.node.argument;
      if (arg.type === "Identifier" && nameSet.has(arg.name)) {
        refs.push({ name: arg.name, file: fileLabel, kind: "assign", scope: "inline-html-handler" });
      }
    });
  }
  return refs;
}

function main() {
  const dashboardSource = fs.readFileSync(DASHBOARD_PATH, "utf8");
  const { functions, variables, constVariables } = collectTopLevelDeclarations(dashboardSource);
  const allNames = [...functions, ...variables];

  const externalReferences = [];
  for (const entry of fs.readdirSync(JS_DIR).sort()) {
    const full = path.join(JS_DIR, entry);
    if (full === DASHBOARD_PATH || !entry.endsWith(".js")) continue;
    const source = fs.readFileSync(full, "utf8");
    const label = path.relative(ROOT, full).replace(/\\/g, "/");
    externalReferences.push(...findExternalReferences(allNames, source, label));
  }
  const html = fs.readFileSync(INDEX_HTML_PATH, "utf8");
  const inlineScriptRe = /<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g;
  let m;
  while ((m = inlineScriptRe.exec(html))) {
    externalReferences.push(
      ...findExternalReferences(allNames, m[1], "frontend/index.html (inline)"),
    );
  }

  // Inline HTML event-handler assignments (see findInlineHtmlHandlerAssignments
  // above): scanned across EVERY .js file INCLUDING dashboard.js itself --
  // unlike findExternalReferences above, dashboard.js's own rendered HTML can
  // and does assign to its own top-level variables this way (e.g.
  // ytdTxColsCollapsed), which is functionally an external (global-scope)
  // write once type="module" makes dashboard.js's own bindings private.
  for (const entry of fs.readdirSync(JS_DIR).sort()) {
    const full = path.join(JS_DIR, entry);
    if (!entry.endsWith(".js")) continue;
    const source = fs.readFileSync(full, "utf8");
    const label = path.relative(ROOT, full).replace(/\\/g, "/");
    externalReferences.push(...findInlineHtmlHandlerAssignments(allNames, source, label));
  }

  const functionSet = new Set(functions);
  const variableSet = new Set(variables);

  // WI-035: the decorator chain is gone (RPHooks registry), but node tests stub
  // window.renderMain/showStepHelp and need the stub to reach dashboard.js's
  // internal calls, so these two stay settable test seams (let + get/set).
  const SETTABLE_TEST_SEAMS = ["renderMain", "showStepHelp"];
  const reassignedFunctions = [...new Set([
    ...externalReferences.filter((r) => r.kind === "assign" && functionSet.has(r.name)).map((r) => r.name),
    ...SETTABLE_TEST_SEAMS.filter((n) => functionSet.has(n)),
  ])].sort();

  const externallyReferencedVariables = [...new Set(
    externalReferences.filter((r) => variableSet.has(r.name)).map((r) => r.name),
  )].sort();

  const report = {
    schema: "dashboard_census_v4",
    functions,
    variables,
    const_variables: constVariables,
    external_references: externalReferences,
    // Functions reassigned (not just called) by another file -- a monkey-patch
    // decorator chain. These need `let name = function(){...}` (reassignable)
    // instead of `function name(){}`, plus a get+set window accessor instead
    // of a one-time Object.assign value copy, so dashboard.js's own internal
    // calls see the same live, externally-wrapped implementation.
    reassigned_functions: reassignedFunctions,
    // Variables read OR written externally. const_variables above is the
    // exception the codemod must check: a const-declared name in this list
    // still only gets a get-only accessor (a setter that reassigns a const
    // binding is a runtime TypeError, "Assignment to constant variable", even
    // if that setter is never actually invoked) -- everything else gets get+set.
    externally_referenced_variables: externallyReferencedVariables,
  };

  // Deterministic output: sort the reference list so the report is
  // byte-identical across runs and platforms (W1-00; readdir order and AST
  // traversal order were not stable, so gate runs rewrote the committed copy).
  const refKey = (r) => [r.file, r.name, r.kind, r.scope].join("|");
  externalReferences.sort((a, b) => {
    const ka = refKey(a);
    const kb = refKey(b);
    return ka < kb ? -1 : ka > kb ? 1 : 0;
  });

  // --out <path> writes the report elsewhere (tests write to a temp path so a
  // gate run never touches the committed copy).
  const outIdx = process.argv.indexOf("--out");
  const outPath = outIdx > -1 && process.argv[outIdx + 1]
    ? path.resolve(process.argv[outIdx + 1])
    : path.join(__dirname, "census_report.json");
  fs.writeFileSync(outPath, JSON.stringify(report, null, 2) + "\n", "utf8");
  console.log(
    `Wrote ${outPath}: ${functions.length} functions (${reassignedFunctions.length} reassigned externally), ` +
      `${variables.length} variables (${externallyReferencedVariables.length} referenced externally), ` +
      `${externalReferences.length} total external references.`,
  );
}

main();
