# AOF Desk

Standalone Windows 11 x64 application for local Urdu/English PDF extraction, Excel master-data reconciliation, selective updates, and form preview/export.

## Safety principles
- Source PDFs and workbooks are never modified in place.
- Native PDF text is extracted before OCR fallback.
- Extracted values are proposals; user approval is required before writing.
- Conflicting account/CIF/CNIC identifiers block bulk updates.
- Never commit real customer documents or personal data to this repository.

## Status
This is the initial application foundation, not a finished release. OCR integration, form-sheet rendering, printing, installer packaging, and real-file acceptance testing remain in progress.

## Development
Python is used only for development/build. End users receive a bundled Windows application and do not install Python.

Requires Python 3.11 for development. Run: pip install -e ".[dev]" then python -m aofdesk.
