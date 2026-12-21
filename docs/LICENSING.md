# AOF Desk — personal-use licensing notes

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

## Personal-use operating boundary

The owner's stated intention is to run AOF Desk personally on their own Windows computer, not to distribute the application or offer it as a service.

- Keep the application and its packages for the owner's own private use. Do not publish, sell, lend, or redistribute the installer, portable folder, or a copy of the application unless the relevant PyMuPDF and other third-party licence conditions have first been satisfied.
- Private local use of the AGPL edition is different from conveying copies to other people. Do not infer that private use grants permission to redistribute a closed-source binary. If the app is later shared, the owner must choose and satisfy an appropriate AGPL-compliant or commercial licensing route.
- The app's main extraction path uses native PDF text and Tesseract. The full Indra multilingual second-opinion engine is optional and must remain disabled unless the owner explicitly chooses it.
- Indra's modified OpenRAIL-M licence contains an output share-alike clause. Keep any Indra-generated OCR candidates and derived outputs private; do not share or submit Indra-derived output to another person or organization without first checking the full licence and obtaining any permissions that may be needed.
- Customer, employer, bank, or other third-party use is outside the stated personal-use scope. Do not use the Indra model for those purposes under this personal-use setup.

This is engineering guidance, not legal advice. The complete third-party licences bundled with the application control.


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
