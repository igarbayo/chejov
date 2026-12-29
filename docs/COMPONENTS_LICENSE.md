# Why this license

chejov is released under the **GNU Affero General Public License, version 3 or later** (`AGPL-3.0-or-later`).

## What it allows and what it asks for

Anyone can use it, study it, change it and share it, also to make money. In return, whoever distributes a modified version has to release it under the same license, and whoever offers one as an online service has to give its code to the users. For example:

- A student runs it on their thesis: they do not have to publish anything. The license covers the program, not the texts it checks or the reports it writes.
- A company improves it and offers it on a paid website: that is fine, but it has to publish its changes.

It comes with no warranty.

## Why not another one

- **MIT, BSD or Apache-2.0** would allow a closed version. That makes little sense for a tool whose point is that anyone can check it.
- **GPL-3.0** would allow a closed version as long as it is only offered online, and a website where you upload your document is the easiest way to reuse this.

There is a single author, who can always move to a more permissive license later. The other way round, whatever was released under MIT stays under MIT.

## What it uses from others

| What | License | In this repository |
|---|---|---|
| Word counts from Wikipedia (`datos/referencia/`) | CC BY-SA 4.0 | yes |
| Inter typeface, inside the diagrams (`docs/*.svg`) | OFL-1.1 | yes, only the letters used |
| FreeLing's Galician dictionary | CC BY-SA 3.0 | no, downloaded |
| FreeLing's Spanish dictionary | LGPL-LR | no, downloaded |
| FreeLing's English dictionary | AGPL, FreeLing's general license | no, downloaded |
| multilingual-e5-base model (only with `--opinion`) | MIT | no, downloaded |
| PyTorch and Transformers (only with `--opinion`) | BSD-3-Clause and Apache-2.0 | no, installed by the user |
| scikit-learn and NumPy (only to recompute the weights) | BSD-3-Clause | no, installed by the user |
| pandoc and pdftotext | GPL | no, run as separate programs |
| Lean 4 | Apache-2.0 | no, run as a separate program |

The dictionary licenses come from FreeLing's `COPYING` file, at the same commit that `chejov/diccionario.py` downloads.

The Wikipedia counts are our own data, made from its articles, and are shared under the same license as the articles. They sit next to the program but do not become AGPL.

**If everything is ever shipped together:** today each user downloads the dictionaries from their source. An installer that bundles them would also have to include their licenses and credit their authors.
