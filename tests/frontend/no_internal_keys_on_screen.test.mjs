// Storage identifiers must never reach the screen. Subsection keys like
// SN_Beneficiary, PC_Homeowner, DI_Group_Daniel, Grandchild_A_529, ISO_2023,
// buffer_1 and Member_1_401k used to be printed verbatim as section headings
// (and the Beneficiary & Titling panel additionally echoed the raw account key
// in parentheses next to the display name). humanizeGroupKey() turns each into
// real copy, and anything unrecognized still gets underscores-to-words rather
// than leaking raw.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sandbox = loadDashboardSandbox();
const { humanizeGroupKey } = sandbox;

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// A rendered heading should never look like snake_case.
const LOOKS_INTERNAL = /[a-z0-9]_[a-z0-9]/i;

describe("humanizeGroupKey maps storage keys to display copy", () => {
  const CASES = {
    SN_Beneficiary: "Special-Needs Beneficiary",
    SN_Trust: "Special-Needs Trust",
    SN_ABLE: "ABLE Account",
    SN_GovBenefits: "Government Benefits",
    PC_Homeowner: "Homeowners Policy",
    PC_Auto: "Auto Policy",
    PC_Umbrella: "Umbrella Policy",
    PC_Targets: "Coverage Targets",
    DI_Scenario: "Disability Scenario",
    Life_1: "Life Policy 1",
    ISO_2023: "ISO Grant (2023)",
    RSU_2024: "RSU Grant (2024)",
    Grandchild_A_529: "Grandchild A — 529 Plan",
    Grandchild_A_Goal: "Grandchild A — Education Goal",
    buffer_1: "Reserve Rule 1",
    next_step_2: "Housing Step 2",
    Divorce_Alimony: "Alimony",
    Divorce_Property: "Property Division",
    Acme_Holdings: "Acme Holdings",
    Business_Checking: "Business Checking",
    Family_Checking: "Family Checking",
  };

  for (const [key, expected] of Object.entries(CASES)) {
    test(`${key} -> ${expected}`, () => {
      assert.equal(humanizeGroupKey(key), expected);
    });
  }
});

describe("humanizeGroupKey never emits a snake_case heading", () => {
  const KEYS = [
    "SN_Beneficiary", "PC_Homeowner", "DI_Group_Someone", "Life_Whole_Someone",
    "Life_Term_Someone", "ISO_2023", "Grandchild_A_529", "buffer_3",
    "next_step_1", "Acme_Holdings", "Business_Checking", "Member_1_401k",
    "Some_Brand_New_Key", "another_unmapped_key",
  ];
  for (const k of KEYS) {
    test(`${k} renders without an underscore`, () => {
      const out = humanizeGroupKey(k);
      assert.ok(out, `${k} produced empty output`);
      assert.ok(
        !LOOKS_INTERNAL.test(out),
        `humanizeGroupKey(${k}) leaked an internal-looking name: ${out}`,
      );
    });
  }
});

describe("curated field help never leaks internal config keys/enum literals", () => {
  // Finding DOC-203 (system review 2026-09-07, Wave 5 item W5-4): the PHASE_VARYING Roth conversion
  // help text once surfaced raw internal config keys and the strategy enum value to end users. The
  // curated help lives in reference_src/field_help.json (served with the rows); read the real file.
  const FORBIDDEN_TOKENS = [
    "roth_phase_count",
    "roth_phase_first_bracket_rate",
    "roth_phase_second_bracket_rate",
    "roth_phase_third_bracket_rate",
    "PHASE_VARYING",
  ];
  const help = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "..", "reference_src", "field_help.json"), "utf8"));
  for (const key of ["roth_phase_count", "roth_phase_first_bracket_rate", "roth_phase_second_bracket_rate", "roth_phase_third_bracket_rate"]) {
    test(`${key} has a curated entry`, () => assert.ok(help[key], `no field_help.json entry for ${key}`));
    const body = JSON.stringify(help[key] || {});
    for (const token of FORBIDDEN_TOKENS) {
      test(`${key} help text does not mention "${token}"`, () => {
        assert.ok(!body.includes(token), `field_help.json's ${key} help text contains the internal token "${token}"`);
      });
    }
  }
});

describe("humanizeGroupKey leaves display copy untouched", () => {
  for (const s of ["Home", "529 Plan 1", "Member 1 Joint Annuity", "Settings", ""]) {
    test(`${JSON.stringify(s)} passes through`, () => {
      assert.equal(humanizeGroupKey(s), s);
    });
  }
});
