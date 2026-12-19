# AOF Desk licensing decision — action required before redistribution

AOF Desk currently has no root project `LICENSE` file. This is intentional until the owner chooses a distribution model; do not treat the public GitHub repository as permission to redistribute the application.

## PyMuPDF licensing

The current application imports PyMuPDF for native PDF text extraction and page rendering. PyMuPDF is offered under either:

1. **GNU AGPL-3.0** — distributing an application that uses the AGPL edition can require the complete corresponding application source to be provided under AGPL terms to recipients.
2. **A commercial license from Artifex** — required if the owner wants to distribute a proprietary/closed-source application while continuing to use PyMuPDF under its commercial terms.

The exact obligations depend on how the application is used and distributed. This note is engineering guidance, not legal advice.

## Available paths

- **Open-source distribution:** select AGPL-3.0 for AOF Desk, include the complete license text and preserve third-party notices.
- **Proprietary/internal distribution:** obtain the appropriate commercial PyMuPDF license from Artifex before distributing the binary under closed-source terms.
- **Permissive open-source distribution:** replace PyMuPDF with a permissively licensed PDF engine, validate text extraction/rendering/OCR region coordinates and form fidelity, then select a compatible project license such as MIT or Apache-2.0.

## Current release gate

Until the owner confirms one of these paths, AOF Desk must not be advertised as having a completed project license or be redistributed externally. The current CI artifacts are engineering test packages, not a licensing clearance.


## Indra OCR model licence boundary

The Indra OCR Python package is Apache-2.0. Its default multilingual model weights are separately licensed under a modified OpenRAIL-M model licence with use restrictions. The Indra Tiny v1 model weights are Apache-2.0 but support printed Latin-script OCR only. AOF Desk bundles only the Tiny v1 weights. The multilingual weights must not be bundled or used for business distribution until the intended use has been checked against the model licence or a commercial licence has been obtained. See the upstream model documentation: https://github.com/datalab-to/indra
