# Learning, correction, and recovery

## Teach AOF Desk a label

AOF Desk keeps a local label-rule file in `AOF-Desk-Data/Learning/label_rules.json` beside the executable when that folder is writable. If the app is launched from a read-only location, it falls back to `%LOCALAPPDATA%/AOF Desk/Learning/label_rules.json`. The app shows the active storage path in the learning screen. Older root-level rule files are migrated without deleting the original copy.
A rule maps a label or phrase to a canonical field. Rules can be scoped to a form
and an output sheet, because the same printed label can mean different things in
different forms. More specific form/sheet rules take precedence over global rules.

The correction workflow should always show the source label, proposed canonical
field, destination sheet/cell, and the sample value before saving a rule. Teaching
a rule changes future suggestions; it must not silently rewrite old workbook data.
Export the rules file for backup or move it to another trusted workstation. Do not
put customer values into rule notes.

## Backups

Before editing, create a timestamped copy of the source workbook in
`AOF-Desk Backups`. Save approved changes to a separate output workbook. Before
restoring over an existing workbook, create another backup of the current file.
Keep backups on a local drive or an approved encrypted location.

## Review safety

- Update, Keep, and Clear are separate decisions. Blank OCR results never mean Clear.
- Every candidate must retain its PDF page and source text.
- Low-confidence or ambiguous candidates require manual correction.
- No OCR engine is assumed to be 100% accurate.

## Manual region teaching

When automatic extraction misses a field, the operator can select its PDF region and run local OCR on the selection. After the operator verifies the result and approves learning, save only the reusable field mapping, form scope, page-relative region anchor, and safe section context. Do not save the selected image, extracted text, or customer value. Reuse the rule only when the form layout matches; otherwise ask for a new selection.

`AOF_Extraction` is an app-owned worksheet in the working copy for candidates and verified corrections. It never replaces the Data sheet as the required-field schema. If it is absent, create it in the working copy only.


## Form revision history and workflow audit

AOF page layouts are fingerprinted locally. A previously unseen layout is marked
for review; it must be checked before its revision is approved. Region-learning
anchors are reused only when their page fingerprint matches exactly. If the
local revision registry is malformed, AOF Desk preserves it as a timestamped
`aof_revisions.corrupt-*.json` recovery file before starting a fresh registry.
Registry updates are written to a validated temporary file and atomically
replaced, so an interrupted write does not destroy the last valid revision list.

After a reviewed workbook is successfully saved, AOF Desk records a local
`workbook_saved` audit event with counts of Update, Clear and total reviewed
fields, plus the save mode. It does not record customer values, customer names,
PDF contents, workbook filenames or output paths. The audit can be exported
alongside field provenance from the Learning/Audit screen.
