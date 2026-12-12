---
name: spec-drift-check
description: Use when reviewing a branch, PR or diff before merge in a repository that has design docs, specs, ADRs or API contracts, or when asked whether a feature is "ready" or "done" - especially when the change touches behaviour a decision record discusses, or adds a feature a doc once rejected or deferred.
---

# Spec Drift Check

## Overview

Code review asks "is the code correct?". Spec drift is a different failure: **code and
documents disagree.** The code skips something a decision record requires, or the code
changes and leaves a document describing the old behaviour. Each side looks fine when
read alone. Reviewers miss drift because they read the code and only skim the documents.

**Core principle:** every document that governs the changed behaviour is part of the
diff under review, including documents the diff did not touch.

## Step 1: Find the governing documents

List the documents that state rules about the behaviour this change touches:

- Decision records (`docs/adr/`), the design spec, the API spec, and the schema docs.
- Search them for the module names, feature names and key nouns in the diff, for
  example `grep -ril "<feature noun>" docs/`.
- Include a document that was *not* edited by the diff. Unedited documents are where
  drift hides.

## Step 2: Fill the drift table (REQUIRED)

One row per concrete statement in those documents that the change touches:

| Document & line | What it says (quote) | What the code does (file:line) | Holds? |
|---|---|---|---|

Check both directions:

- **Code falls short of the doc.** Every MUST, "requires" or "the UI renders…" in a
  governing document is checked against the code that should implement it. Shortcuts,
  such as raw slices, whole-page extraction or a placeholder, count as drift when the
  doc asks for more.
- **Doc falls behind the code.** For every behaviour the change adds or alters, ask what
  the documents now say about it. Watch for an option recorded as **rejected,
  deferred, "later" or "out of scope"** that this change implements. The record now
  gives the reader a false history and needs an amendment.
- **Guards the doc relies on must be able to fail.** If a document says a check
  protects something, read the check. A check that compares a value with itself, or
  with a copy of the same configuration, can never fire.

## Step 3: Report

Report each drift finding with both sides quoted: the document line and the code line.
Say which side should change. Keep drift findings in the same ranked list as other
findings. Drift that misleads a reader about why the system is built this way is not
cosmetic.

## Common Mistakes

| Mistake | Fix |
|---|---|
| Only reading docs the diff edited | Search `docs/` for the feature's nouns (Step 1) |
| "Docs should be updated" with no specific line | Quote the stale sentence and the code that contradicts it |
| Checking that code matches the spec, never the reverse | Ask what each doc now says about the new behaviour |
| Trusting a guard because it exists | Confirm its two sides can actually differ |
