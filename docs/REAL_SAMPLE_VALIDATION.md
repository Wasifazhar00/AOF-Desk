# PDF sample validation notes

Date: 2026-12-18  
Inputs: user-supplied four-page PDF digital account-opening PDF and
`AOF_Auto_Latest_v13.xlsx`. The source files and customer values are not
included in this repository.

## PDF structure observed

- Four pages total.
- Pages 1, 2 and 4 contain a selectable English text layer and native table
  geometry.
- Urdu text extraction is corrupted by the embedded font mapping; Urdu labels
  therefore require crop-only OCR from the detected label cells.
- Page 3 is the declaration page and is excluded from the normal field table
  pipeline.
- Page 4 repeats account title, account number, account type and mobile number,
  and includes the specimen-signature-card fields. These occurrences must keep
  their page provenance and must not silently replace page 1 values.
- Empty cells are present (for example email and conditional identity/financial
  fields). They must remain empty candidates, not disappear from the review.

## Workbook structure observed

The workbook has `Data`, `PDF_Extractor`, `Labels`, `Urdu_Map`, multiple
output form sheets, and a `VBA_Setup` instruction sheet. The Data sheet is the
destination authority; PDF_Extractor provides printed-label hints and target
cells; Labels provides English aliases and Urdu reference labels; Urdu_Map
contains a codepoint-to-base-letter mapping.

The Data sheet in the supplied sample was already populated with a different
customer identity from the PDF. No values were written to the supplied file.
The PDF pipeline now returns the existing Data identity so the UI can block
first-PDF updates when account number, CIF or CNIC conflicts. Starting **New
customer** creates the app-owned clean working copy and intentionally clears
only configured Data destination cells.

## Expected applicability review

The supplied PDF is an individual salaried account sample. Its configured
workbook mapping has 45 update rows. A manual review of native PDF table labels
found 28 directly represented configured targets; the new Branch header parser
adds the separate branch code and branch name targets. The remaining 15 rows
are conditional sections not present in this sample: public-servant grade,
funds-provider details, and e-remittance details.

This is a sample applicability check, not an automated pairing-accuracy score.
It does **not** establish the >=95% production acceptance threshold. The exact
pairing accuracy and Urdu character error rate still require a manually
transcribed, independently checked gold set across representative PDF PDFs.

## Safety and outstanding validation

- No source workbook or source PDF is modified by the application.
- Existing Data identity is checked before the first PDF review; a mismatch
  blocks saving until the operator starts a clean customer session or uses a
  workbook that matches the PDF.
- Branch code and branch name are parsed separately from the printed
  `Branch: code - name` header.
- Conditional business-only fields are not populated from an ordinary
  employer-name label for a salaried/government customer. Nature of Business
  requires its own explicit printed label; employer name is never copied into
  that field. An inapplicable business-name candidate is marked read-only for
  this customer and cannot be approved for writing.
- Every candidate still requires operator review; this patch does not
  automatically approve a field.
- A real Windows machine with networking disabled must still be used to verify
  launch, OCR and workbook output.
- PyMuPDF licensing must be selected before redistribution. The repository
  currently documents its AGPL-3.0/commercial terms; this patch does not grant
  commercial redistribution rights.
