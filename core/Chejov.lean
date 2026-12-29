/-
Core of chejov: what it means for a document to be right, an executable checker, and the proof
that the two always say the same.

It assumes that the input data is good: reading the text and deciding what is a concept is out of scope.
-/
namespace Chejov

/-- An occurrence of a concept outside the headings. -/
structure Use where
  pos : Nat
  par : Nat          -- paragraph
  root : Bool        -- it is in a root
  announced : Bool       -- the sentence points to where it is introduced

structure Concept where
  intro : Nat        -- position where it is introduced
  introPar : Nat
  uses : List Use

abbrev Doc := List Concept

/-! ## Specification -/

def Order (c : Concept) : Prop := ∀ u ∈ c.uses, c.intro ≤ u.pos ∨ u.announced = true

def Reused (c : Concept) : Prop := ∃ u ∈ c.uses, c.intro < u.pos ∧ u.par ≠ c.introPar

def IsRoot (d : Doc) (i : Nat) : Prop := ∃ c, d[i]? = some c ∧ ∃ u ∈ c.uses, u.root = true

/-- `i` helps introduce `j`: it is used in the paragraph where `j` is introduced. -/
def Helps (d : Doc) (i j : Nat) : Prop :=
  ∃ b c, d[i]? = some b ∧ d[j]? = some c ∧ ∃ u ∈ b.uses, u.par = c.introPar

/-- The path of a concept to a root. -/
inductive Reaches (d : Doc) : Nat → Prop
  | root {i} : IsRoot d i → Reaches d i
  | step {i j} : Helps d i j → Reaches d j → Reaches d i

/-! ## Checker -/

def order (c : Concept) : Bool := c.uses.all fun u => decide (c.intro ≤ u.pos) || u.announced

def reused (c : Concept) : Bool :=
  c.uses.any fun u => decide (c.intro < u.pos) && decide (u.par ≠ c.introPar)

def isRoot (d : Doc) (i : Nat) : Bool :=
  match d[i]? with
  | some c => c.uses.any (·.root)
  | none => false

def helps (d : Doc) (i j : Nat) : Bool :=
  match d[i]?, d[j]? with
  | some b, some c => b.uses.any fun u => decide (u.par = c.introPar)
  | _, _ => false

/-- Each live one is a root, or helps another one that comes later in the list. -/
def grounded (d : Doc) : List Nat → Bool
  | [] => true
  | i :: l => grounded d l && (isRoot d i || l.any (helps d i))

/-- None of the missing ones had to be there. -/
def closed (d : Doc) (v : List Nat) : Bool :=
  (List.range d.length).all fun i => v.contains i || (!isRoot d i && v.all fun j => !helps d i j)

/-! ## Proofs -/

theorem order_iff (c : Concept) : order c = true ↔ Order c := by
  simp [order, Order]

theorem reused_iff (c : Concept) : reused c = true ↔ Reused c := by
  simp [reused, Reused]

theorem isRoot_iff (d : Doc) (i : Nat) : isRoot d i = true ↔ IsRoot d i := by
  unfold isRoot IsRoot
  cases h : d[i]? <;> simp

theorem helps_iff (d : Doc) (i j : Nat) : helps d i j = true ↔ Helps d i j := by
  unfold helps Helps
  cases h : d[i]? <;> cases h' : d[j]? <;> simp

theorem grounded_reaches (d : Doc) : ∀ v, grounded d v = true → ∀ i ∈ v, Reaches d i
  | [], _, i, hi => by cases hi
  | k :: l, h, i, hi => by
    simp only [grounded, Bool.and_eq_true, Bool.or_eq_true, List.any_eq_true] at h
    have ih := grounded_reaches d l h.1
    cases hi with
    | tail _ hi => exact ih i hi
    | head =>
      cases h.2 with
      | inl r => exact .root ((isRoot_iff d k).1 r)
      | inr r =>
        obtain ⟨j, hj, a⟩ := r
        exact .step ((helps_iff d k j).1 a) (ih j hj)

theorem closed_reaches (d : Doc) (v : List Nat) (h : closed d v = true) :
    ∀ i, Reaches d i → i ∈ v := by
  have inside : ∀ i, i < d.length → i ∈ v ∨ (¬ IsRoot d i ∧ ∀ j ∈ v, ¬ Helps d i j) := by
    intro i hi
    have := List.all_eq_true.1 h i (List.mem_range.2 hi)
    simp only [Bool.or_eq_true, List.contains_iff_mem, Bool.and_eq_true, Bool.not_eq_true',
      List.all_eq_true] at this
    refine this.imp id fun ⟨r, a⟩ => ⟨fun e => ?_, fun j hj e => ?_⟩
    · rw [(isRoot_iff d i).2 e] at r; cases r
    · have := a j hj; rw [(helps_iff d i j).2 e] at this; cases this
  intro i hi
  induction hi with
  | @root i r =>
    obtain ⟨c, hc, _⟩ := id r
    obtain ⟨hl, _⟩ := List.getElem?_eq_some_iff.1 hc
    exact (inside i hl).elim id fun x => absurd r x.1
  | @step i j a _ ih =>
    obtain ⟨b, _, hb, _⟩ := id a
    obtain ⟨hl, _⟩ := List.getElem?_eq_some_iff.1 hb
    exact (inside i hl).elim id fun x => absurd a (x.2 j ih)

/-- If the list of live ones passes both tests, it is exactly the set of those that reach a root. -/
theorem alive_iff (d : Doc) (v : List Nat) (h : (grounded d v && closed d v) = true) (i : Nat) :
    i ∈ v ↔ Reaches d i := by
  rw [Bool.and_eq_true] at h
  exact ⟨grounded_reaches d v h.1 i, closed_reaches d v h.2 i⟩

/-! ## Searching for occurrences

The text is a list of sequences of pieces (lemmas or symbols, numbered), and each concept has some forms, which are
sequences too. In words, every form that starts at a place counts; in formulas, only the longest one: where it says
`n_A` there is no `n`. -/

/-- The form `f` starts at position `k` of `s`. -/
def OccursAt (f s : List Nat) (k : Nat) : Prop := f ≠ [] ∧ f <+: s.drop k

/-- No other form that starts there is longer. -/
def Longest (fs : List (List Nat)) (s : List Nat) (k : Nat) (f : List Nat) : Prop :=
  ∀ g ∈ fs, OccursAt g s k → g.length ≤ f.length

def occursAt (f t : List Nat) : Bool := !f.isEmpty && f.isPrefixOf t

/-- The forms (by their number) that start at `t`. -/
def startingAt (fs : List (List Nat)) (formula : Bool) (t : List Nat) : List Nat :=
  (List.range fs.length).filter fun j =>
    match fs[j]? with
    | some f => occursAt f t && (!formula || fs.all fun g => !occursAt g t || decide (g.length ≤ f.length))
    | none => false

/-- Pairs (position, form). -/
def occurrences (fs : List (List Nat)) (formula : Bool) (s : List Nat) : List (Nat × Nat) :=
  (List.range s.length).flatMap fun k => (startingAt fs formula (s.drop k)).map fun j => (k, j)

theorem occursAt_iff (f s : List Nat) (k : Nat) : occursAt f (s.drop k) = true ↔ OccursAt f s k := by
  cases f <;> simp [occursAt, OccursAt]

theorem occursAt_inside {f s : List Nat} {k : Nat} (h : OccursAt f s k) : k < s.length := by
  apply Nat.lt_of_not_le
  intro hk
  obtain ⟨hf, hp⟩ := h
  rw [List.drop_eq_nil_of_le hk] at hp
  exact hf (List.prefix_nil.1 hp)

/-- No occurrence is missing and none is extra. -/
theorem occurrences_iff (fs : List (List Nat)) (formula : Bool) (s : List Nat) (k j : Nat) :
    (k, j) ∈ occurrences fs formula s ↔
      ∃ f, fs[j]? = some f ∧ OccursAt f s k ∧ (formula = true → Longest fs s k f) := by
  have key : j ∈ startingAt fs formula (s.drop k) ↔
      ∃ f, fs[j]? = some f ∧ OccursAt f s k ∧ (formula = true → Longest fs s k f) := by
    unfold startingAt
    rw [List.mem_filter, List.mem_range]
    constructor
    · rintro ⟨_, h⟩
      cases hj : fs[j]? with
      | none => simp [hj] at h
      | some f =>
        simp only [hj, Bool.and_eq_true, Bool.or_eq_true, Bool.not_eq_true', List.all_eq_true,
          decide_eq_true_eq] at h
        refine ⟨f, rfl, (occursAt_iff f s k).1 h.1, fun hm g hg hh => ?_⟩
        rcases h.2 with h2 | h2
        · rw [hm] at h2; cases h2
        · rcases h2 g hg with h3 | h3
          · rw [(occursAt_iff g s k).2 hh] at h3; cases h3
          · exact h3
    · rintro ⟨f, hj, hh, hl⟩
      refine ⟨(List.getElem?_eq_some_iff.1 hj).1, ?_⟩
      simp only [hj, Bool.and_eq_true, Bool.or_eq_true, Bool.not_eq_true', List.all_eq_true,
        decide_eq_true_eq]
      refine ⟨(occursAt_iff f s k).2 hh, ?_⟩
      cases formula with
      | false => exact .inl rfl
      | true =>
        refine .inr fun g hg => ?_
        cases hg' : occursAt g (s.drop k) with
        | false => exact .inl rfl
        | true => exact .inr (hl rfl g hg ((occursAt_iff g s k).1 hg'))
  unfold occurrences
  rw [List.mem_flatMap]
  constructor
  · rintro ⟨k', _, h⟩
    obtain ⟨j', hj', he⟩ := List.mem_map.1 h
    cases he
    exact key.1 hj'
  · intro h
    have hk : k < s.length := by obtain ⟨_, _, hh, _⟩ := h; exact occursAt_inside hh
    exact ⟨k, List.mem_range.2 hk, List.mem_map.2 ⟨j, key.2 h, rfl⟩⟩

/-! ## Program -/

def numbers (s : String) : Option (List Nat) := ((s.splitOn " ").filter (· ≠ "")).mapM (·.toNat?)

/-- Lines `f` (a form), `t` (pieces of text) and `m` (pieces of a formula). -/
def searchProgram (lines : List String) : IO UInt32 := do
  let parse := fun (c : String) => (lines.filter (·.startsWith c)).mapM fun l => numbers ((l.drop 1).toString)
  match parse "f", parse "t", parse "m" with
  | some fs, some ts, some ms =>
    if fs.length + ts.length + ms.length ≠ lines.length then
      IO.eprintln "malformed input"; return 2
    for (formula, ss) in [(false, ts), (true, ms)] do
      for s in ss do
        IO.println ("a" ++ String.join ((occurrences fs formula s).map fun (k, j) => s!" {k}:{j}"))
    return 0
  | _, _, _ => IO.eprintln "malformed input"; return 2

/-- Finds the live ones. Nothing has to be proved about this function: what it returns is checked. -/
def search (d : Doc) : Nat → List Nat → List Nat
  | 0, v => v
  | n + 1, v =>
    match (List.range d.length).find? fun i => !v.contains i && (isRoot d i || v.any (helps d i)) with
    | some i => search d n (i :: v)
    | none => v

/-- One line per concept: intro par ; pos par root announced ; … -/
def parseConcept (s : String) : Option Concept := do
  let ts := s.splitOn ";"
  let ns := fun (t : String) => ((t.splitOn " ").filter (· ≠ "")).mapM (·.toNat?)
  match ← ns (ts.headD "") with
  | [a, p] =>
    let us ← (ts.drop 1).mapM fun t => do
      match ← ns t with
      | [x, q, r, w] => if r ≤ 1 ∧ w ≤ 1 then some ⟨x, q, r == 1, w == 1⟩ else none
      | _ => none
    some ⟨a, p, us⟩
  | _ => none

end Chejov

open Chejov in
def main (args : List String) : IO UInt32 := do
  let txt ← IO.FS.readFile (args.headD "")
  let lines := (txt.splitOn "\n").filter (· ≠ "")
  if args.contains "--search" then
    return ← searchProgram lines
  match lines.mapM parseConcept with
  | none => IO.eprintln "malformed input"; return 2
  | some d =>
    let v := search d d.length []
    if !(grounded d v && closed d v) then
      IO.eprintln "the search does not pass the check"; return 2
    let mut k := 0
    for c in d do
      IO.println s!"{k} {if order c then 1 else 0} {if reused c then 1 else 0} {if v.contains k then 1 else 0}"
      k := k + 1
    return 0

#print axioms Chejov.order_iff
#print axioms Chejov.reused_iff
#print axioms Chejov.alive_iff
#print axioms Chejov.occurrences_iff
