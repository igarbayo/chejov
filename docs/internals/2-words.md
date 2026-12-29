# 2. Words: the language processing

**Receives:** the visible text. **Gives back:** every word with its class and its lemma, and the phrases.

There is no language model here. It is a dictionary, a few rules about neighbours and one table per language. The same word in the same place always gets the same class.

## The dictionary

The dictionaries come from [FreeLing](https://github.com/TALP-UPC/FreeLing), an open project for language analysis. Each line has a form followed by pairs of lemma and tag:

```
trees tree NNS
```

`dictionary.load` turns them into `form -> {(lemma, tag)}`. The first letter of the tag is what matters most: `N` noun, `A` adjective, `V` verb, and `C`, `D`, `P`, `S` for the small words. Galician and Spanish share the same tags. English uses others, so the table `PENN` translates them on loading and the rest of the code sees only one system.

The files are downloaded once, from a fixed commit, and their SHA-256 is checked **every time they are loaded**. A different dictionary would give different results.

## Five classes

Each word falls into exactly one:

| Class | What it is | Examples | What it does in a phrase |
|---|---|---|---|
| nominal | nouns, adjectives, participles, **and any unknown word** | tree, random, bagging | it can be a concept |
| link | articles and prepositions | of, the, with | it joins two nominals |
| adverb | those that end in -ly | highly | it can go inside a phrase |
| function | conjunctions, pronouns, auxiliaries | that, is, when | it ends the phrase |
| verb | words that can only be a verb | reduces, grows | it ends the phrase |

`Recognizer.kind` looks at the word and at the previous one, in this order:

1. Is it in the list of links of the language? Then, link.
2. Is it a small word? Then, function.
3. Does the dictionary say it can be a noun, an adjective or a participle? Then, nominal. In doubt between noun and verb, noun wins.
4. Does the dictionary only know it as a verb? Then, verb, unless there is a determiner right before ("the *use*").
5. Not in the dictionary? In Galician and Spanish it may be a verb with a pronoun attached (*úsase*, *calcularlo*): the ending is removed and what is left is looked up. If that does not work, **nominal**.

The last step is on purpose. Technical words are precisely the ones missing from a general dictionary, so an unknown word is always offered as a candidate.

Then there is a second pass: a word that is nominal somewhere in the document is nominal everywhere. If the text says "the bias" once, "bias" cannot be a verb three pages later.

In the example:

```
Bagging    nominal     lemma: bag
reduces    verb        lemma: reduce
the        link
variance   nominal     lemma: variance
of         link
the        link
trees      nominal     lemma: tree
```

"bagging" gets the lemma "bag" because the dictionary knows it as a form of that verb. It looks odd, but it does no harm: a lemma is only a key to group forms, and what is shown is the most common form in the text.

## Lemmas

The lemma groups "tree" and "trees". From the dictionary it takes, in this order, the noun, the adjective or the verb, and if there are several, the first alphabetically, so that the result does not depend on the order of a set. For an unknown word it removes the `-s` or `-es` only if the singular also appears in the document: "ROCs" becomes "roc" if "ROC" is there.

## Phrases

A phrase goes from one nominal to another, with links and adverbs in between, and it is as long as possible. From `Recognizer.phrases`:

```
Averaging | many | trees trained on different samples | is | called bagging
```

"many" and "is" are function words, so they cut. No phrase crosses a full stop, a comma, a `BREAK` or a blank line.

This gives a guarantee that the rest depends on: **a concept of several words is always inside a phrase**, and each of its content words is a nominal. Nothing can be a concept without having been offered. It is tested (`test_every_nominal_is_in_a_phrase`), and it does not depend on how often a word appears or on whether it is in italics.

## Sentences

A sentence ends in `.`, `?` or `!` followed by space and a capital letter. This rule does not cut at "e.g. the". It does cut at "Dr. Smith", which is rare in this kind of text.

## Everything about a language in one place

`language.py` has one object `Language` per language, with some thirty fields: lists of words and regular expressions. No other file asks which language it is. Some of the fields:

| Field | What for | In English |
|---|---|---|
| `links`, `function_words`, `determiners` | the classes above | of, the, with… |
| `before` | words that name what comes after them | "is called …", "known as …" |
| `after` | words that define what comes before them | "… is a", "… consists of" |
| `let_be`, `apposition`, `introduces` | how a symbol is introduced | "let … be", "where $n$ is the number" |
| `defines`, `supposes`, `self_reference`, `step` | why a sentence is not a claim | "we use", "this chapter" |
| `reasons`, `inherits` | how a claim leans on something | "because", "therefore" |
| `thousands` | how to read 42,484 | "," |

`detect_language` counts how many times the most typical words of each language appear. The winner needs at least three, and 1.3 times as many as the second. If not, it does not choose: it asks you. Galician and Spanish are close enough that a guess could be wrong and look fine.

## Where it falls short

- It does not analyse the sentence. It does not know what the subject of a verb is, and it approximates it by order.
- A word the dictionary has only as a verb, and that never appears with a determiner, is lost as a concept. The command `listing` writes those words to `discarded.tsv`.
- Galician is the language with more work behind it. English and Spanish were added later, and measured with fewer texts.
