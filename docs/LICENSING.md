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

The Indra OCR Python package is Apache-2.0. AOF Desk now bundles the full
multilingual default model weights from
https://huggingface.co/datalab-to/indra-ocr at tag `v1.2.0`, paired with
`indra-ocr==1.3.1`. These weights use a separate modified OpenRAIL-M licence
(`MODEL_LICENSE` upstream; distributed as `models/indra_default/LICENSE`
inside the app), not Apache-2.0. The upstream model card expressly permits
personal and research use, subject to the complete licence's use restrictions,
attribution, distribution and share-alike conditions. This AOF Desk project is
designated for the owner's personal use only; it is not intended for employer,
bank, customer, third-party or commercial use. The model may not be used to
compete with Datalab products or services. Read
[the complete upstream model licence](https://github.com/datalab-to/indra/blob/main/MODEL_LICENSE)
and the bundled copy before using it.

The model's OCR outputs are also covered by the model licence's share-alike
clause. Keep model-derived outputs private for this personal-use workflow and
do not redistribute them without checking the complete licence conditions.
The build downloads the model only at build time; the installed app runs with
Hugging Face offline mode enabled. Math weights are excluded. Indra results
remain second-opinion candidates and require operator verification; Tesseract
Urdu/English remains the fallback. This is engineering guidance, not legal
advice.
