# Third-Party Notices

NEXUS CHESS AI 1.0.0 is a Windows terminal application. This file summarizes
third-party components and is not legal advice. Review the exact license texts
distributed with each dependency before commercial redistribution.

| Component | Version / source | License | Distribution note |
| --- | --- | --- | --- |
| Python runtime | CPython 3.12 | PSF License | Bundled by PyInstaller |
| pydantic | 2.14.4 | MIT | Bundled |
| pydantic-settings | 2.16.4 | MIT | Bundled |
| python-chess | 1.999 | GPL-3.0-or-later | Bundled in Python code; GPL obligations apply |
| chess | 1.11.2 | GPL-3.0-or-later | Dependency of python-chess |
| rich | 14.3.4 | MIT | Bundled |
| typer | 0.29.3 | MIT | Bundled |
| Playwright Python | 1.65.3 | Apache-2.0 | Optional browser integration |
| MSS | 10.2.0 | MIT | Optional perception dependency |
| OpenCV Python | 4.14.0.94 | Apache-2.0 | Optional perception dependency |
| NumPy | 2.5.5 | BSD-3-Clause | Optional perception dependency |
| Pillow | 12.3.0 | HPND | Optional perception/template dependency |
| PyInstaller | 6.22.3 | GPL-2.0-or-later with bootloader exception | Build-time/packaging; exception applies to bootloader |
| Stockfish | 19, external executable | GPL-3.0-or-later | NOT bundled; user supplies it and must comply with GPL source/notice obligations |
| Google Chrome | external installation | Google Chrome Terms | NOT bundled; user installs Chrome |

## GPL components

`python-chess` is GPL-3.0-or-later. The Stockfish engine is GPL-3.0-or-later.
If a distribution includes either, the distributor must satisfy the applicable
GPL requirements, including source-code availability/offer and notices for the
GPL-covered work. This project does not bundle Stockfish. Anyone redistributing a
binary built with python-chess must independently evaluate GPL compliance.

## Chess piece templates

`src/chess_ai/perception/assets/templates/standard/*.png` are 128x128 rasterized
chess glyphs generated locally from the installed Windows `Segoe UI Symbol` font
by `scripts/generate_piece_templates.py`. They are test/fixture assets, not copied
from a commercial chess site. The underlying Windows font may itself be subject
to Microsoft font licensing; public/commercial redistribution of the rasterized
assets has not been separately licensed. For a public commercial release,
regenerate or replace these assets with original or clearly licensed artwork.

## Local fixtures and tests

All browser fixtures, synthetic boards, and screenshots in tests are local test
artifacts. No public chess site data, cookies, credentials, or commercial assets
are included.

## Code signing and antivirus

The 1.0.0 executable is unsigned unless a code-signing certificate is supplied
by the distributor. SHA-256 checksums verify integrity, not publisher identity.
No antivirus certification is claimed.
