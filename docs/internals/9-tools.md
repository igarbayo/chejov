# 9. Tools around it

## Text with R inside: `weave.py`

Some LaTeX documents compute their numbers when they are compiled, with knitr: the source says `\rinline{mean(x)}` and the PDF says 27.4. If chejov read the source, it would not see the numbers, the tables or the captions that come from R.

`weave` runs the R code and leaves in `woven/` the text the reader sees. The sources are not touched.

1. **It runs each file** with `knitr`, in order and one at a time, in a temporary folder.
2. **It reads the figures.** With `pdftotext` it extracts what is written inside each plot (axes, legends) and adds it after the `\includegraphics`, in a `figurelabel` environment. That is how a word in a plot counts as a use.
3. **It works out where each line comes from.** `line_map` compares source and result with `difflib`. This is approximate, so `computed` corrects it: it looks for the line around each `\rinline`, which can only be in one place, and fixes that line exactly.
4. **It writes `origin.json`**, with the checksums of the sources, the map of lines and where each computed number ended up.

That is why a message about the woven text gives you the line of **your** file. And a number that came out of R counts as strong evidence of a claim: it is known which code gives it.

If you change a source later, `check` notices because of the checksums, and asks you to weave again.

## The page to classify: `classify.py`

It is optional. It opens a page to say, word by word, whether it is ordinary, a concept or already known, and to confirm where each concept is introduced. It is a server from Python's own library and a single HTML file, with no frameworks.

It listens only on your computer, but any website open in the browser could try to talk to it. So:

- it only answers if the address is `127.0.0.1` or `localhost`, which stops a website that pretends to be local;
- to save, it asks for a header, `X-Chejov`, that another website cannot send without permission, and it is never given;
- the page can only load what it already carries inside.

**It never overwrites your work.** When saving, the page sends back the checksum of the decisions it loaded. If the file changed in the meantime, in another tab or by hand, it is not saved and you are told. The file is written apart and swapped at the end, so a power cut cannot leave half of it.

## Looking without checking: `listing.py` and `symbols.py`

`listing` writes two tables: `words.tsv`, with each word and the phrases where it appears, and `discarded.tsv`, with everything that was left out and why. `symbols` does the same with the formulas. They are useful to see what chejov reads when a result surprises you.
