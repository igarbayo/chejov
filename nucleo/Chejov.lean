/-
Núcleo de chejov: qué significa que un documento esté bien, un comprobador ejecutable y la
demostración de que los dos dicen siempre lo mismo.

Supone que los datos de entrada son buenos: leer el texto y decidir qué es un concepto queda fuera.
-/
namespace Chejov

/-- Una aparición de un concepto fuera de los títulos. -/
structure Uso where
  pos : Nat
  par : Nat          -- párrafo
  raiz : Bool        -- está en una raíz
  avisa : Bool       -- la oración remite a donde se presenta

structure Concepto where
  intro : Nat        -- posición donde se presenta
  parIntro : Nat
  usos : List Uso

abbrev Doc := List Concepto

/-! ## Especificación -/

def Orden (c : Concepto) : Prop := ∀ u ∈ c.usos, c.intro ≤ u.pos ∨ u.avisa = true

def Retoma (c : Concepto) : Prop := ∃ u ∈ c.usos, c.intro < u.pos ∧ u.par ≠ c.parIntro

def EsRaiz (d : Doc) (i : Nat) : Prop := ∃ c, d[i]? = some c ∧ ∃ u ∈ c.usos, u.raiz = true

/-- `i` ayuda a presentar `j`: se usa en el párrafo donde se presenta `j`. -/
def Ayuda (d : Doc) (i j : Nat) : Prop :=
  ∃ b c, d[i]? = some b ∧ d[j]? = some c ∧ ∃ u ∈ b.usos, u.par = c.parIntro

/-- El recorrido de un concepto hasta una raíz. -/
inductive Llega (d : Doc) : Nat → Prop
  | raiz {i} : EsRaiz d i → Llega d i
  | paso {i j} : Ayuda d i j → Llega d j → Llega d i

/-! ## Comprobador -/

def orden (c : Concepto) : Bool := c.usos.all fun u => decide (c.intro ≤ u.pos) || u.avisa

def retoma (c : Concepto) : Bool :=
  c.usos.any fun u => decide (c.intro < u.pos) && decide (u.par ≠ c.parIntro)

def esRaiz (d : Doc) (i : Nat) : Bool :=
  match d[i]? with
  | some c => c.usos.any (·.raiz)
  | none => false

def ayuda (d : Doc) (i j : Nat) : Bool :=
  match d[i]?, d[j]? with
  | some b, some c => b.usos.any fun u => decide (u.par = c.parIntro)
  | _, _ => false

/-- Cada vivo es una raíz o ayuda a otro que va detrás en la lista. -/
def fundados (d : Doc) : List Nat → Bool
  | [] => true
  | i :: l => fundados d l && (esRaiz d i || l.any (ayuda d i))

/-- Ninguno de los que faltan tenía que estar. -/
def cerrado (d : Doc) (v : List Nat) : Bool :=
  (List.range d.length).all fun i => v.contains i || (!esRaiz d i && v.all fun j => !ayuda d i j)

/-! ## Demostraciones -/

theorem orden_iff (c : Concepto) : orden c = true ↔ Orden c := by
  simp [orden, Orden]

theorem retoma_iff (c : Concepto) : retoma c = true ↔ Retoma c := by
  simp [retoma, Retoma]

theorem esRaiz_iff (d : Doc) (i : Nat) : esRaiz d i = true ↔ EsRaiz d i := by
  unfold esRaiz EsRaiz
  cases h : d[i]? <;> simp

theorem ayuda_iff (d : Doc) (i j : Nat) : ayuda d i j = true ↔ Ayuda d i j := by
  unfold ayuda Ayuda
  cases h : d[i]? <;> cases h' : d[j]? <;> simp

theorem fundados_llega (d : Doc) : ∀ v, fundados d v = true → ∀ i ∈ v, Llega d i
  | [], _, i, hi => by cases hi
  | k :: l, h, i, hi => by
    simp only [fundados, Bool.and_eq_true, Bool.or_eq_true, List.any_eq_true] at h
    have ih := fundados_llega d l h.1
    cases hi with
    | tail _ hi => exact ih i hi
    | head =>
      cases h.2 with
      | inl r => exact .raiz ((esRaiz_iff d k).1 r)
      | inr r =>
        obtain ⟨j, hj, a⟩ := r
        exact .paso ((ayuda_iff d k j).1 a) (ih j hj)

theorem cerrado_llega (d : Doc) (v : List Nat) (h : cerrado d v = true) :
    ∀ i, Llega d i → i ∈ v := by
  have dentro : ∀ i, i < d.length → i ∈ v ∨ (¬ EsRaiz d i ∧ ∀ j ∈ v, ¬ Ayuda d i j) := by
    intro i hi
    have := List.all_eq_true.1 h i (List.mem_range.2 hi)
    simp only [Bool.or_eq_true, List.contains_iff_mem, Bool.and_eq_true, Bool.not_eq_true',
      List.all_eq_true] at this
    refine this.imp id fun ⟨r, a⟩ => ⟨fun e => ?_, fun j hj e => ?_⟩
    · rw [(esRaiz_iff d i).2 e] at r; cases r
    · have := a j hj; rw [(ayuda_iff d i j).2 e] at this; cases this
  intro i hi
  induction hi with
  | @raiz i r =>
    obtain ⟨c, hc, _⟩ := id r
    obtain ⟨hl, _⟩ := List.getElem?_eq_some_iff.1 hc
    exact (dentro i hl).elim id fun x => absurd r x.1
  | @paso i j a _ ih =>
    obtain ⟨b, _, hb, _⟩ := id a
    obtain ⟨hl, _⟩ := List.getElem?_eq_some_iff.1 hb
    exact (dentro i hl).elim id fun x => absurd a (x.2 j ih)

/-- Si la lista de vivos pasa las dos pruebas, es exactamente el conjunto de los que llegan. -/
theorem vivos_iff (d : Doc) (v : List Nat) (h : (fundados d v && cerrado d v) = true) (i : Nat) :
    i ∈ v ↔ Llega d i := by
  rw [Bool.and_eq_true] at h
  exact ⟨fundados_llega d v h.1 i, cerrado_llega d v h.2 i⟩

/-! ## Programa -/

/-- Busca los vivos. No hace falta demostrar nada de esta función: lo que devuelve se comprueba. -/
def buscar (d : Doc) : Nat → List Nat → List Nat
  | 0, v => v
  | n + 1, v =>
    match (List.range d.length).find? fun i => !v.contains i && (esRaiz d i || v.any (ayuda d i)) with
    | some i => buscar d n (i :: v)
    | none => v

/-- Una línea por concepto: intro par ; pos par raiz avisa ; … -/
def leerConcepto (s : String) : Option Concepto := do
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
  let lineas := (txt.splitOn "\n").filter (· ≠ "")
  match lineas.mapM leerConcepto with
  | none => IO.eprintln "entrada mal formada"; return 2
  | some d =>
    let v := buscar d d.length []
    if !(fundados d v && cerrado d v) then
      IO.eprintln "la búsqueda no pasa la comprobación"; return 2
    let mut k := 0
    for c in d do
      IO.println s!"{k} {if orden c then 1 else 0} {if retoma c then 1 else 0} {if v.contains k then 1 else 0}"
      k := k + 1
    return 0

#print axioms Chejov.orden_iff
#print axioms Chejov.retoma_iff
#print axioms Chejov.vivos_iff
