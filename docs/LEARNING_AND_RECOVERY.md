# Learning, correction, and recovery

## Teach AOF Desk a label

AOF Desk keeps a local label-rule file at `%LOCALAPPDATA%\AOF-Desk\label_rules.json`.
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
- A conflicting account number, CIF, or identity number blocks bulk updates.
- No OCR engine is assumed to be 100% accurate.
