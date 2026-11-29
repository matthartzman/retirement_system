#!/usr/bin/env node
// Inline on*= handler codemod and check (system review 2026-11-28, W3-01 / ARC-01).
//
//   node tools/js_codemod/inline_handlers.mjs --check    fail on any inline handler or unregistered action (CI)
//   node tools/js_codemod/inline_handlers.mjs --report   census of the inline handlers still present, no writes
//   node tools/js_codemod/inline_handlers.mjs --apply    the one-time conversion (2026-11-29), kept for the record
//
// The conversion renamed every inline handler attribute whose body is a plain list of calls (onclick="f(1,this)")
// to data-on-<event>="..." with the body unchanged; frontend/js/action_dispatch.js runs those lists against an
// explicit registry, with no eval. Each called function was registered in the module that declares it, or as a
// window lookup at event time when the page only reaches it through window. Bodies with expressions, assignments
// or member calls were rewritten by hand into calls of small named actions.
//
// --check: every data-on-* list (in templates, string concatenations and the HTML pages) fits the dispatcher's
// grammar and names registered actions; any string literal shaped like a call list of registered-looking names
// (deleteIconBtn(`deleteX(${i})`), menu items, message actions) names registered actions too; no planner file
// registers a name another planner file also registers; and no inline on*= handler is left.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as babelParser from "@babel/parser";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const EVENT_NAMES = new Set([
  "click", "change", "input", "focus", "blur", "toggle", "keydown", "keyup", "submit",
  "drop", "dragstart", "dragover", "dragend", "dragenter", "dragleave",
]);
// Names an inline handler would resolve on the element or the document before window.
const ELEMENT_SCOPE = new Set([
  "value", "checked", "open", "focus", "blur", "click", "select", "remove", "form", "name", "id", "title",
  "hidden", "style", "dataset", "closest", "parentNode", "parentElement", "children", "close", "write",
  "type", "disabled", "textContent", "innerHTML", "classList", "files", "selectedIndex", "options",
]);
const TOKENS = { "this": "el", "this.value": "value", "this.checked": "checked", "this.open": "open", "event": "event" };

export function targetFiles() {
  const js = fs.readdirSync(path.join(ROOT, "frontend", "js")).filter((f) => f.endsWith(".js")).map((f) => `frontend/js/${f}`);
  return [
    ...js,
    "frontend/index.html", "frontend/plan_assumptions.html",
    "admin_app/frontend/index.html", "admin_app/frontend/admin.js", "admin_app/frontend/users.js", "admin_app/frontend/processes.js",
  ];
}

// ---------- locating handlers ----------

function walk(node, fn) {
  if (!node || typeof node.type !== "string") return;
  fn(node);
  for (const key of Object.keys(node)) {
    if (key === "loc" || key === "leadingComments" || key === "trailingComments") continue;
    const v = node[key];
    if (Array.isArray(v)) v.forEach((c) => c && typeof c.type === "string" && walk(c, fn));
    else if (v && typeof v.type === "string") walk(v, fn);
  }
}

const SLOT = "\u0001";
const ATTR_RE = /(?<![A-Za-z0-9_\-.$])on([a-z]+)=(\\?["']|&quot;)/g;
const DATA_ON_RE = /(?<![A-Za-z0-9_.$])data-on-([a-z]+)=(\\?["']|&quot;)/g;

// A "segment" is literal text from one string or template literal, flattened so each ${} slot is one
// SLOT character, with a map from flattened offset to source offset.
function segmentsOfJs(src, { concat = false } = {}) {
  const ast = babelParser.parse(src, { sourceType: "module", errorRecovery: true, allowReturnOutsideFunction: true });
  const segs = [];
  const consumed = new Set();
  const isPlus = (n) => n && n.type === "BinaryExpression" && n.operator === "+";
  walk(ast.program, (n) => {
    if (consumed.has(n)) return;
    if (concat && isPlus(n)) {
      // 'a="f(' + i + ')"': flatten the + chain into one cooked text, non-literal parts as slots.
      const leaves = [];
      const flatten = (x) => (isPlus(x) ? (consumed.add(x), flatten(x.left), flatten(x.right)) : leaves.push(x));
      flatten(n);
      if (!leaves.some((x) => x.type === "StringLiteral" || x.type === "TemplateLiteral")) return;
      let flat = "";
      const map = [];
      const slots = [];
      const put = (text, at) => { for (const ch of text) { flat += ch; map.push(at); } };
      for (const x of leaves) {
        if (x.type === "StringLiteral") { put(x.value, x.start); consumed.add(x); }
        else if (x.type === "TemplateLiteral") {
          x.quasis.forEach((q, i) => {
            put(q.value.cooked ?? "", q.start);
            if (i < x.expressions.length) { put(SLOT, q.end); slots.push({ expr: src.slice(x.expressions[i].start, x.expressions[i].end) }); }
          });
          consumed.add(x);
        } else { put(SLOT, x.start); slots.push({ expr: src.slice(x.start, x.end) }); }
      }
      map.push(n.end);
      segs.push({ kind: "concat", flat, map, slots, quote: "" });
      return;
    }
    if (n.type === "TemplateLiteral") {
      let flat = "";
      const map = [];
      const slots = [];
      n.quasis.forEach((q, i) => {
        for (let k = q.start; k < q.end; k++) { map.push(k); flat += src[k]; }
        if (i < n.expressions.length) {
          const next = n.quasis[i + 1];
          slots.push({ start: q.end, end: next.start, expr: src.slice(n.expressions[i].start, n.expressions[i].end), node: n.expressions[i] });
          map.push(q.end);
          flat += SLOT;
        }
      });
      map.push(n.end - 1);
      segs.push({ kind: "template", flat, map, slots, quote: "`" });
    } else if (n.type === "StringLiteral") {
      const flat = src.slice(n.start + 1, n.end - 1);
      const map = [];
      for (let k = n.start + 1; k < n.end; k++) map.push(k);
      segs.push({ kind: "string", flat, map, slots: [], quote: src[n.start] });
    }
  });
  return segs;
}

function segmentsOfHtml(src) {
  const map = [];
  for (let k = 0; k <= src.length; k++) map.push(k);
  return [{ kind: "html", flat: src, map, slots: [], quote: "" }];
}

function findHandlers(file, re = ATTR_RE) {
  const src = fs.readFileSync(path.join(ROOT, file), "utf8");
  const segs = file.endsWith(".html") ? segmentsOfHtml(src) : segmentsOfJs(src, { concat: re === DATA_ON_RE });
  const out = [];
  for (const seg of segs) {
    re.lastIndex = 0;
    let m;
    while ((m = re.exec(seg.flat))) {
      const event = m[1];
      if (!EVENT_NAMES.has(event)) continue;
      const delim = m[2];
      const bodyStart = m.index + m[0].length;
      const close = seg.flat.indexOf(delim, bodyStart);
      const line = src.slice(0, seg.map[m.index]).split("\n").length;
      const h = { file, line, event, delim, segKind: seg.kind, segQuote: seg.quote };
      if (close < 0) {
        h.problem = "attribute not closed inside one literal (string concatenation)";
        out.push(h);
        continue;
      }
      const bodyFlat = seg.flat.slice(bodyStart, close);
      const slotIdx = [];
      let si = 0;
      for (let k = 0; k < seg.flat.length && k < close; k++) {
        if (seg.flat[k] === SLOT) {
          if (k >= bodyStart) slotIdx.push(seg.slots[si]);
          si++;
        }
      }
      h.srcStart = seg.map[m.index];
      h.srcEnd = seg.map[close + delim.length - 1] + 1;
      h.raw = src.slice(h.srcStart, h.srcEnd);
      h.bodyFlat = bodyFlat;
      h.slots = slotIdx.map((s) => s.expr);
      out.push(h);
    }
  }
  return { src, handlers: out };
}

// ---------- understanding a body ----------

function cookJs(text, quote) {
  // Undo the JS string/template escapes of the container literal (HTML files have none).
  if (!quote) return text;
  return text.replace(/\\(u\{[0-9a-fA-F]+\}|u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|[\s\S])/g, (all, c) => {
    if (c[0] === "u" && c.length > 1) return String.fromCodePoint(parseInt(c.replace(/[u{}]/g, ""), 16));
    if (c[0] === "x" && c.length === 3) return String.fromCharCode(parseInt(c.slice(1), 16));
    return { n: "\n", t: "\t", r: "\r", b: "\b", f: "\f", v: "\v", 0: "\0" }[c] ?? c;
  });
}

function decodeHtml(text) {
  return text.replace(/&(quot|#39|apos|amp|lt|gt|#34);/g, (_a, e) => ({ quot: '"', "#39": "'", apos: "'", amp: "&", lt: "<", gt: ">", "#34": '"' })[e]);
}

// Splits cooked handler code at SLOT markers, telling for each slot whether it sits inside a JS string
// literal of the handler code (and which one) or bare in code.
function lexSlots(code) {
  const slots = [];
  let q = null;
  let strStart = -1;
  let strIndex = -1;
  let n = 0;
  for (let k = 0; k < code.length; k++) {
    const c = code[k];
    if (c === SLOT) { slots.push({ inString: q !== null, strIndex: q !== null ? strIndex : -1 }); continue; }
    if (q) {
      if (c === "\\") { k++; continue; }
      if (c === q) q = null;
    } else if (c === "'" || c === '"' || c === "`") {
      q = c; strStart = k; strIndex = n++;
    }
  }
  void strStart;
  return slots;
}

function parseBody(code) {
  try {
    const ast = babelParser.parse(`(function(){${code}\n})`, { sourceType: "script", allowReturnOutsideFunction: true });
    return ast.program.body[0].expression.body.body;
  } catch (e) {
    return null;
  }
}

function src(node, code) { return code.slice(node.start - 12, node.end - 12); }

function isRef(node) {
  // this / event followed by plain property reads: this.value, this.dataset.key, this.files[0], event.key
  let n = node;
  while (n.type === "MemberExpression") {
    if (n.computed ? n.property.type !== "NumericLiteral" : n.property.type !== "Identifier") return false;
    n = n.object;
  }
  return n.type === "ThisExpression" || (n.type === "Identifier" && n.name === "event");
}

function isLiteralArg(node) {
  if (!node) return false;
  switch (node.type) {
    case "NumericLiteral": case "BooleanLiteral": case "NullLiteral": case "StringLiteral": return true;
    case "Identifier": return /^(__S\d+__)+$/.test(node.name) || node.name === "undefined";
    case "UnaryExpression": return node.operator === "-" && node.argument.type === "NumericLiteral";
    case "ArrayExpression": return node.elements.every(isLiteralArg);
    case "ObjectExpression": return node.properties.every((p) => p.type === "ObjectProperty" && !p.computed && isLiteralArg(p.value));
    default: return false;
  }
}

// The dispatcher's call-list grammar: name(args); event.stopPropagation(); event.preventDefault(); return false
function stmtFits(st) {
  if (st.type === "ReturnStatement") return !!st.argument && st.argument.type === "BooleanLiteral" && st.argument.value === false;
  // A statement that is one ${} slot is a call list built at run time; the literal scan in check() covers those.
  if (st.type === "ExpressionStatement" && st.expression.type === "Identifier" && /^(__S\d+__)+$/.test(st.expression.name)) return "flag";
  if (st.type !== "ExpressionStatement" || st.expression.type !== "CallExpression") return false;
  const { callee, arguments: args } = st.expression;
  if (callee.type === "MemberExpression" && callee.object.type === "Identifier" && callee.object.name === "event" && !callee.computed
    && ["stopPropagation", "preventDefault"].includes(callee.property.name) && !args.length) return "flag";
  if (callee.type !== "Identifier") return false;
  return args.every((a) => isLiteralArg(a) || isRef(a)) ? callee.name : false;
}

export function analyse(h) {
  if (h.problem) return { kind: "manual", why: h.problem };
  if (h.bodyFlat.trim() === SLOT && h.slots.length === 1) return { kind: "manual", why: "whole handler body is built at run time" };
  let code = h.segKind === "html" || h.segKind === "concat" ? h.bodyFlat : cookJs(h.bodyFlat, h.segQuote);
  code = decodeHtml(code);
  const lex = lexSlots(code);
  let k = 0;
  const named = code.replace(new RegExp(SLOT, "g"), () => `__S${k++}__`);
  const stmts = parseBody(named);
  if (!stmts) return { kind: "manual", why: "body does not parse", code: named };
  const free = new Set();
  for (const st of stmts) walk(st, (n) => { if (n.type === "Identifier") free.add(n.name); });
  const stripped = named.replace(/(["'])(?:\.|(?!\1).)*\1/g, '""');
  const bare = [...free].filter((n) => ELEMENT_SCOPE.has(n)).filter((n) => new RegExp(String.raw`(^|[^.\w$])${n}\b(?!\s*:)`).test(stripped));
  const info = { code: named, lex, bareElementNames: bare };
  const fits = stmts.map(stmtFits);
  if (stmts.length && fits.every(Boolean) && !bare.length) {
    return { kind: "list", names: fits.filter((f) => typeof f === "string" && f !== "flag"), ...info };
  }
  return { kind: "wrapper", ...info };
}

// ---------- report ----------

function report(outPath) {
  const all = [];
  for (const f of targetFiles()) {
    if (!fs.existsSync(path.join(ROOT, f))) continue;
    for (const h of findHandlers(f).handlers) all.push({ ...h, a: analyse(h) });
  }
  const by = (k) => all.filter((x) => x.a.kind === k);
  const lines = [];
  lines.push(`total ${all.length}; list ${by("list").length}; wrapper ${by("wrapper").length}; manual ${by("manual").length}`);
  const perFile = {};
  for (const x of all) perFile[x.file] = (perFile[x.file] || 0) + 1;
  lines.push(JSON.stringify(perFile));
  for (const x of by("manual")) lines.push(`MANUAL ${x.file}:${x.line} on${x.event} ${x.a.why} :: ${(x.raw || "").slice(0, 160)}`);
  for (const x of by("wrapper")) lines.push(`WRAP ${x.file}:${x.line} on${x.event} :: ${x.a.code.slice(0, 160)}${x.a.bareElementNames.length ? "  [element-scope: " + x.a.bareElementNames + "]" : ""}`);
  const names = new Map();
  for (const x of by("list")) for (const n of x.a.names) names.set(n, [...(names.get(n) || []), `${x.file}:${x.line}`]);
  lines.push(`NAMES (${names.size}):`, ...[...names].map(([n, w]) => `${n}	${w.length}	${w[0]}`));
  const text = lines.join("\n") + "\n";
  if (outPath) fs.writeFileSync(outPath, text);
  else process.stdout.write(text);
}

// ---------- apply ----------

// Which module owns each name: its one top-level declaration, provided window only ever gets that same binding
// (Object.assign(window, { name }) or window.name = name in that module). Anything else is reached through window.
function owners() {
  const decl = new Map();
  const win = new Map();
  const add = (m, k, v) => m.set(k, [...(m.get(k) || []), v]);
  const dir = path.join(ROOT, "frontend", "js");
  for (const f of fs.readdirSync(dir).filter((x) => x.endsWith(".js"))) {
    const ast = babelParser.parse(fs.readFileSync(path.join(dir, f), "utf8"), { sourceType: "module", errorRecovery: true });
    for (let st of ast.program.body) {
      if (st.type === "ExportNamedDeclaration" && st.declaration) st = st.declaration;
      if (st.type === "FunctionDeclaration" && st.id) add(decl, st.id.name, f);
      if (st.type === "VariableDeclaration") for (const d of st.declarations) if (d.id.type === "Identifier") add(decl, d.id.name, st.kind === "const" ? f : `${f}(${st.kind})`);
    }
    walk(ast.program, (n) => {
      const isWin = (o) => o && o.type === "Identifier" && (o.name === "window" || o.name === "globalThis");
      if (n.type === "CallExpression" && n.callee.type === "MemberExpression" && n.callee.object.name === "Object" && n.callee.property.name === "assign" && isWin(n.arguments[0]) && n.arguments[1]?.type === "ObjectExpression") {
        for (const p of n.arguments[1].properties) if (p.type === "ObjectProperty") add(win, p.key.name || p.key.value, { f, same: p.value.type === "Identifier" && p.value.name === (p.key.name || p.key.value) });
      }
      if (n.type === "AssignmentExpression" && n.left.type === "MemberExpression" && isWin(n.left.object) && !n.left.computed) add(win, n.left.property.name, { f, same: n.right.type === "Identifier" && n.right.name === n.left.property.name });
      if (n.type === "CallExpression" && n.callee.type === "MemberExpression" && n.callee.object.name === "Object" && n.callee.property.name === "defineProperty" && isWin(n.arguments[0]) && n.arguments[1]?.type === "StringLiteral") add(win, n.arguments[1].value, { f, same: false });
    });
  }
  const ownerOf = (name) => {
    const d = decl.get(name) || [];
    const w = win.get(name) || [];
    return d.length === 1 && !d[0].includes("(") && w.every((x) => x.f === d[0] && x.same) ? d[0] : null;
  };
  ownerOf.known = (name) => decl.has(name) || win.has(name);
  return ownerOf;
}

// Call-shaped strings that are CSS or text, not call lists.
const NOT_ACTIONS = new Set(["rgb", "rgba", "hsl", "hsla", "url", "calc", "translate", "translateX", "translateY", "scale", "rotate", "min", "max", "clamp", "blur"]);
const CLASSIC = new Set(["frontend/js/settings_renderer.js", "frontend/js/plan_assumptions.js"]);
// Where HTML pages' window-only names are registered.
const HTML_HOST = { "frontend/index.html": "frontend/js/navigation.js" };

function wrapNames(prefix, names, suffix, eol) {
  const lines = [];
  let cur = prefix;
  for (const [k, n] of names.entries()) {
    const piece = n + (k < names.length - 1 ? ", " : "");
    if (cur.length + piece.length > 118 && cur !== prefix) { lines.push(cur.trimEnd()); cur = "  "; }
    cur += piece;
  }
  lines.push(cur + suffix);
  return lines.join(eol);
}

function apply() {
  const ownerOf = owners();
  const direct = new Map(); // owner file -> Set(names)
  const global = new Map(); // host file -> Set(names)
  const edits = new Map(); // file -> [{start, end, text}]
  for (const f of targetFiles()) {
    if (f.startsWith("admin_app/") || CLASSIC.has(f) || f === "frontend/plan_assumptions.html") continue;
    const { handlers } = findHandlers(f);
    for (const h of handlers) {
      const a = analyse(h);
      if (a.kind !== "list") continue;
      const at = h.srcStart;
      edits.set(f, [...(edits.get(f) || []), { start: at, end: at + 2, text: "data-on-" }]);
      for (const n of a.names) {
        const owner = ownerOf(n);
        if (owner) { const of = `frontend/js/${owner}`; direct.set(of, new Set([...(direct.get(of) || []), n])); }
        else { const host = HTML_HOST[f] || f; global.set(host, new Set([...(global.get(host) || []), n])); }
      }
    }
  }
  const files = new Set([...edits.keys(), ...direct.keys(), ...global.keys()]);
  for (const f of files) {
    const p = path.join(ROOT, f);
    let src = fs.readFileSync(p, "utf8");
    const eol = src.includes("\r\n") ? "\r\n" : "\n";
    for (const e of (edits.get(f) || []).sort((x, y) => y.start - x.start)) src = src.slice(0, e.start) + e.text + src.slice(e.end);
    if (f.endsWith(".js")) {
      const REG = "Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { ";
      const d = [...(direct.get(f) || [])].sort();
      const g = [...(global.get(f) || [])].sort().map((n) => `${n}: (...a) => window.${n}(...a)`);
      const tail = [d, g].filter((x) => x.length).map((x) => wrapNames(REG, x, " });", eol));
      if (tail.length) src += (src.endsWith(eol) ? "" : eol) + tail.join(eol) + eol;
    }
    fs.writeFileSync(p, src);
    console.log(`${f}: ${(edits.get(f) || []).length} handlers, ${(direct.get(f) || new Set()).size} direct, ${(global.get(f) || new Set()).size} global`);
  }
}

// ---------- check ----------

// Separate pages: the same name may be registered once per page.
const PAGE_OF = (f) => (f.startsWith("admin_app/") ? "admin" : f.endsWith("plan_assumptions.js") || f.endsWith("plan_assumptions.html") ? "assumptions" : f.endsWith("settings_renderer.js") ? "settings" : "planner");

export function check() {
  const registered = new Set();
  const registeredBy = new Map();
  const problems = [];
  const lists = [];
  for (const f of targetFiles()) {
    const p = path.join(ROOT, f);
    if (!fs.existsSync(p)) continue;
    const src = fs.readFileSync(p, "utf8").split(/\r?\n/).filter((l) => !/^\s*\/\//.test(l)).join("\n");
    for (const m of src.matchAll(/registerCalls\(\{([^}]*)\}\)/g)) m[1].split(",").map((x) => x.trim().split(":")[0].trim().replace(/["']/g, "")).filter(Boolean).forEach((n) => registered.add(n));
    for (const m of src.matchAll(/registerGlobalCalls\("([^"]*)"\)/g)) m[1].split(/\s+/).filter(Boolean).forEach((n) => registered.add(n));
    for (const m of src.matchAll(/registerAction\(\s*["']([\w$.]+)["']/g)) registered.add(m[1]);
    for (const m of src.matchAll(/__rpActionRegistry[^;]*?\{([^}]*)\}\)/g)) {
      for (const entry of m[1].split(",").map((x) => x.trim()).filter(Boolean)) {
        const n = entry.split(":")[0].trim().replace(/["']/g, "");
        registered.add(n);
        if (/=> window\.[\w$]+\(\.\.\.a\)$/.test(entry)) continue; // a window lookup: identical wherever it is registered
        const key = `${PAGE_OF(f)}:${n}`;
        if (registeredBy.has(key) && registeredBy.get(key) !== f) problems.push(`${n} is registered by both ${registeredBy.get(key)} and ${f}`);
        registeredBy.set(key, f);
      }
    }
    if (/(?<![\w.$-])on(click|change|input|focus|blur|toggle|keydown|keyup|submit|drop|dragstart|dragover|dragend)=["'\\]/m.test(src.split(/\r?\n/).filter((l) => !/^\s*\/\//.test(l)).join("\n"))) problems.push(`${f}: still has an inline on*= handler`);
    for (const h of findHandlers(f, DATA_ON_RE).handlers) {
      const a = analyse(h);
      if (a.kind === "list") lists.push({ h, names: a.names });
      else if (a.why === "whole handler body is built at run time") continue;
      else problems.push(`${f}:${h.line} data-on-${h.event}: ${a.why || "not a plain call list"} :: ${(a.code || h.raw || "").slice(0, 140)}`);
    }
  }
  for (const { h, names } of lists) for (const n of names) if (!registered.has(n)) problems.push(`${h.file}:${h.line} data-on-${h.event}: ${n} is not registered`);
  // Call lists built at run time (deleteIconBtn(`deleteX(${i})`), menu items, message actions) are string literals
  // elsewhere: any literal that parses as a call list of known page functions must name registered actions.
  const ownerOf = owners();
  for (const f of targetFiles().filter((x) => x.endsWith(".js"))) {
    const p = path.join(ROOT, f);
    if (!fs.existsSync(p)) continue;
    for (const seg of segmentsOfJs(fs.readFileSync(p, "utf8"))) {
      if (!/\(/.test(seg.flat) || seg.flat.length > 400 || /data-on-|<\w/.test(seg.flat)) continue;
      let k = 0;
      const code = cookJs(seg.flat, seg.quote).replace(new RegExp(SLOT, "g"), () => `__S${k++}__`);
      const stmts = parseBody(code);
      if (!stmts || !stmts.length) continue;
      const fits = stmts.map(stmtFits);
      if (!fits.every(Boolean)) continue;
      const names = fits.filter((x) => typeof x === "string" && x !== "flag");
      if (!names.length || names.some((n) => NOT_ACTIONS.has(n)) || !/^\s*[a-z_$][\w$.]*\(/.test(code)) continue;
      void ownerOf;
      for (const n of names) if (!registered.has(n)) problems.push(`${f}: call-list string "${code.slice(0, 80)}" calls ${n}, which is not registered`);
    }
  }
  return problems;
}

// Distinct names frontend/js puts on window (Object.assign(window, {...}), window.x = ..., defineProperty(window, "x")).
// W3-02's falling ceiling: it drops as callers move from bare globals to imports.
export function countWindowGlobals() {
  const names = new Set();
  const isWin = (o) => o && o.type === "Identifier" && ["window", "globalThis", "global"].includes(o.name);
  const dir = path.join(ROOT, "frontend", "js");
  for (const f of fs.readdirSync(dir).filter((x) => x.endsWith(".js"))) {
    const ast = babelParser.parse(fs.readFileSync(path.join(dir, f), "utf8"), { sourceType: "module", errorRecovery: true });
    walk(ast.program, (n) => {
      const call = n.type === "CallExpression" && n.callee.type === "MemberExpression" && n.callee.object.name === "Object" && isWin(n.arguments[0]);
      if (call && n.callee.property.name === "assign" && n.arguments[1]?.type === "ObjectExpression") {
        for (const p of n.arguments[1].properties) if (p.type === "ObjectProperty") names.add(p.key.name || p.key.value);
      }
      if (call && n.callee.property.name === "defineProperty" && n.arguments[1]?.type === "StringLiteral") names.add(n.arguments[1].value);
      if (n.type === "AssignmentExpression" && n.left.type === "MemberExpression" && isWin(n.left.object) && !n.left.computed) names.add(n.left.property.name);
    });
  }
  return names.size;
}

const argv = process.argv.slice(2);
if (argv[0] === "--globals") console.log(countWindowGlobals());
if (argv[0] === "--check") {
  const problems = check();
  for (const p of problems) console.log(p);
  console.log(`${problems.length} problem(s)`);
  process.exitCode = problems.length ? 1 : 0;
}
if (argv[0] === "--report") report(argv[1] === "--out" ? argv[2] : null);
if (argv[0] === "--apply") apply();
export { findHandlers, owners };
