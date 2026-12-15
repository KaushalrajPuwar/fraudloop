# Report build assets

Rebuild from the repository root:

```sh
python3 docs/report-assets/build-report.py
```

Requires existing local Pandoc and XeLaTeX on `PATH`. No Docker, services, Python packages, or network calls are used by the build. Fonts are bundled (Arimo and Roboto Mono, with their license texts).

The Markdown is the content source. Its HTML identity card has a matching TeX representation in the build script. The script adapts the generated design reference to paged A4 output with six deliberate page groups, running furniture, tables, and code. `report-header.tex` holds the PDF typography and layout rules; `juice-reference.html` records the visual direction, not report claims.

Validation: six A4 pages; all six rendered with `pdftoppm` and visually inspected. PDF text contains the requested team, authors, IDs, course and repository URL. Body content from section 1 onward is byte-identical to the original Markdown. Font subsets are embedded. No table of contents is generated. Existing project measurements remain historical report claims and were not re-run as part of formatting.
