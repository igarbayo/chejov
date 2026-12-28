# Spec: chejov

- **Estado:** reconocedor hecho (28-12-2026); el resto, por hacer.
- **Decisiones de Nacho:** repo aparte del TFG, sin IA, y la lista de conceptos se clasifica a mano una vez.

## 1. Reconocer (hecho)

1. Se tapa lo que no es prosa (fórmulas, código, citas) con blancos, sin mover ninguna posición.
2. Cada palabra cae en una sola clase: nominal, enlace, adverbio en -mente, cerrada o verbo. Una palabra desconocida es siempre nominal. Una forma verbal es nominal si en algún sitio lleva determinante o cifra delante.
3. Los sintagmas son máximos: de nominal a nominal, con enlaces y adverbios en medio.

**Por qué se decide por palabras y no por frases.** Todo concepto de varias palabras contiene alguna palabra nominal. Si todas las nominales están clasificadas, un concepto solo se escapa si todas sus palabras se marcaron como corrientes. No depende de la frecuencia ni del formato.

**Se garantiza** (con pruebas): ninguna posición se mueve; toda palabra leída tiene una clase; toda nominal está en un sintagma; lo no ofrecido sale en `descartado.tsv`.

**No se garantiza:** que el diccionario acierte (un nombre que solo conste como verbo, sin determinante en todo el texto, va a `descartado.tsv`), ni que se lean bien macros que no están en la lista de `reconocer.py`.

## 2. Decidir (por hacer)

Una decisión por palabra, guardada en un fichero versionado: `corriente`, `concepto` (con sus sintagmas y sinónimos) o `conocido` (el lector ya lo sabe). Una palabra sin decidir es un error, con fichero y línea.

## 3. Comprobar (por hacer)

- Nada se usa antes de presentarse, salvo aviso explícito. Bloquea.
- Todo lo presentado se retoma después. Avisa.
- Todo lo presentado llega, paso a paso, a un resultado o conclusión. Avisa.
- Reglas propias, como «lo del cap. 3 se usa en el cap. 4».

Las excepciones llevan motivo; si sobran, fallan. Un segundo programa independiente repasa el resultado. Por decidir: cómo se señala dónde se presenta cada concepto. La propuesta es la primera aparición, corregible en la lista.

## 4. Símbolos (por hacer)

Las fórmulas se tapan y se cuentan, pero no se analizan todavía.
