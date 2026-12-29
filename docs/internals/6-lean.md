# 6. The core in Lean

Tests show that a program works on the cases you thought of. A proof covers all of them. [Lean](https://lean-lang.org) is a language where you can write a program, write what it should do, and prove that they agree. The computer checks every step of the proof.

`core/Chejov.lean` has fewer than 300 lines and uses no libraries, not even Mathlib.

## What is proved and what is not

| Part | Proved? |
|---|---|
| That the checks of CH01, CH03 and CH04 say exactly what their definition says | **yes** |
| That the same holds for "this claim reaches some evidence" | **yes**, with the same theorem |
| That the search finds every use of a concept and none extra | **yes** |
| That the Python code does the same as the Lean code | no: both results are compared on your text |
| Reading the file, classes, lemmas | no: tested |
| That something *is* a concept or a claim | it cannot be: it is a criterion, and it is measured |

## The shape of the file

Everything comes twice: once as a definition for people, and once as a program.

From `core/Chejov.lean`:

```lean
def Order (c : Concept) : Prop := ∀ u ∈ c.uses, c.intro ≤ u.pos ∨ u.announced = true
```

This is a statement (`Prop`): "for every use, either it comes after the introduction or it is announced". It cannot be run. This one can, because it gives `true` or `false`:

```lean
def order (c : Concept) : Bool := c.uses.all fun u => decide (c.intro ≤ u.pos) || u.announced
```

And the theorem says that they are the same:

```lean
theorem order_iff (c : Concept) : order c = true ↔ Order c := by
  simp [order, Order]
```

If someone changes the program and it no longer matches the definition, the file does not compile. `reused_iff` does the same with CH03.

## Reaching a root

This is the interesting one. "Reaches" is defined by induction, with the two ways of being alive:

```lean
inductive Reaches (d : Doc) : Nat → Prop
  | root {i} : IsRoot d i → Reaches d i
  | step {i j} : Helps d i j → Reaches d j → Reaches d i
```

Because it is inductive, only what can be built in a finite number of steps counts. Two concepts that only help each other are not alive.

Proving that a search algorithm finds exactly this set is laborious. There is a shorter way: **do not prove the search; check its answer**. The search gives a list `v`, and two tests are run on it:

- `grounded`: each one in the list is a root, or helps another one that comes later in the list. So everyone in the list deserves to be there.
- `closed`: nobody outside the list is a root or helps someone in it. So nobody is missing.

The theorem says that these two tests are enough:

```lean
theorem alive_iff (d : Doc) (v : List Nat) (h : (grounded d v && closed d v) = true) (i : Nat) :
    i ∈ v ↔ Reaches d i := by
```

The search can have any bug at all. If it does, the tests fail and the program stops with "the search does not pass the check", but it never gives a wrong answer.

The order in `grounded` ("later in the list") is what stops a circle from holding itself up.

### The same theorem for claims

"This claim reaches some evidence" has the same shape as "this concept reaches a root". `to_lean`, in `claims.py`, takes advantage of that: it presents each sentence as a concept in its own paragraph, the evidence as the root, and inheriting as helping. With no new theorem, Lean also checks the claims.

## The search for uses

The text is a list of numbers (one per lemma), and so is each form of a concept. `OccursAt f s k` means that `f` starts at position `k` of `s`, and `Longest` that no other form starting there is longer. The theorem:

```lean
theorem occurrences_iff (fs : List (List Nat)) (formula : Bool) (s : List Nat) (k j : Nat) :
    (k, j) ∈ occurrences fs formula s ↔
      ∃ f, fs[j]? = some f ∧ OccursAt f s k ∧ (formula = true → Longest fs s k f) := by
```

Read from left to right, none is extra. From right to left, none is missing. The last part is the rule for formulas: the longest form wins.

The Lean version tries each form at each position. The Python one uses a trie and is much faster. That they are so different is good: it would be hard for both to be wrong in the same way.

## How it is used with a real text

`core.py` is the bridge:

1. `export` turns the document into numbers. One line per concept: `intro par ; pos par root announced ; …`. For the example:

   ```
   2 2;2 2 0 1;3 2 0 1;5 4 1 0
   1 2;0 1 0 0;1 2 0 0;4 4 1 0;6 4 1 0
   ```

   The second is "bagging": introduced at position 1, paragraph 2. Its first use is at position 0, and is not announced.

2. Lean answers with three verdicts per line: order, used again, reaches a root. For "bagging", `0 1 1`: it fails CH01 and passes the other two.

3. `core.py` compares them with what `analyse` found, and also every occurrence and every claim. If something does not match, it says `MISMATCH`.

```
2 concepts, 6 verdicts; 7 sentences; 7 occurrences of 2 terms: they match the Lean core
```

## How to know the proofs are not cheating

Lean has a word, `sorry`, that accepts any theorem without proof, and it also allows adding axioms. At the end of the file, `#print axioms` lists what each theorem depends on. CI rejects anything other than Lean's three standard axioms (`propext`, `Quot.sound` and `Classical.choice`). A `sorry` would show up there as `sorryAx`.
