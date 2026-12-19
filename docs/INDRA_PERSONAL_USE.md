# Indra multilingual model — personal-use notice

AOF Desk bundles the default multilingual Indra OCR model from
https://huggingface.co/datalab-to/indra-ocr at the immutable upstream tag
`v1.2.0`, used with `indra-ocr==1.3.1` and `math=False`.

## Intended use in this project

This AOF Desk installation is intended exclusively for the owner's personal
use and personal research. It is not intended for use by an employer, a bank,
a customer, a third party, or as a commercial service. Do not share this
installation, model files, model derivatives, or model outputs with another
person unless you first ensure that the recipient is bound by the upstream
model licence and all its restrictions.

The full upstream model licence is distributed beside the model weights as
`models/indra_default/LICENSE`. Read it before using the model. The model
licence is a modified OpenRAIL-M licence; it is not the same as the Apache-2.0
licence covering the Python package.

The upstream terms describe personal/research use as permitted, while
prohibiting unlawful use and use that competes with Datalab's products or
services. They also impose attribution, redistribution, use-restriction and
share-alike conditions. This notice is a practical reminder, not a replacement
for the complete upstream licence.

## Privacy and processing

The model is downloaded only during the Windows build. The installed app loads
the local model files with Hugging Face offline mode enabled. Customer PDFs,
workbooks and OCR text are not sent to Datalab, Hugging Face, or any cloud OCR
service by this integration.

## Scope and safeguards

- The multilingual model supports Urdu and many other scripts, printed text,
  handwriting, page orientation, layout and tables.
- Math-recognition weights are excluded to reduce package size.
- Indra is a second-opinion OCR candidate. It never silently overwrites
  Tesseract/native PDF text and never writes values to the Data worksheet.
- Every Indra candidate must be compared with the source PDF and approved by
  the operator.
- Tesseract Urdu/English remains available as the fallback OCR engine.
- Model performance on the owner's AOF templates still requires validation
  against redacted or synthetic samples; general benchmark scores are not an
  accuracy guarantee for these forms.
