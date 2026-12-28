# Spec: chejov

- **Estado:** programado (28-12-2026). Falta que Nacho clasifique las palabras; hasta entonces no hay resultado sobre la memoria.
- **Decisiones de Nacho:** repo aparte del TFG, sin IA, y la lista de conceptos se clasifica a mano una vez.

## 1. Reconocer (hecho)

1. Se tapa lo que no es prosa (fórmulas, código, citas) con blancos, sin mover ninguna posición.
2. Cada palabra cae en una sola clase: nominal, enlace, adverbio en -mente, cerrada o verbo. Una palabra desconocida es siempre nominal. Una forma verbal es nominal si en algún sitio lleva determinante o cifra delante.
3. Los sintagmas son máximos: de nominal a nominal, con enlaces y adverbios en medio.

**Por qué se decide por palabras y no por frases.** Todo concepto de varias palabras contiene alguna palabra nominal. Si todas las nominales están clasificadas, un concepto solo se escapa si todas sus palabras se marcaron como corrientes. No depende de la frecuencia ni del formato.

**Se garantiza** (con pruebas): ninguna posición se mueve; toda palabra leída tiene una clase; toda nominal está en un sintagma; lo no ofrecido sale en `descartado.tsv`.

Un `$` sin pareja, una llave sin cerrar o una fórmula con una línea en blanco paran la lectura.

**No se garantiza:** que el diccionario acierte (un nombre que solo conste como verbo, sin determinante en todo el texto, va a `descartado.tsv`), ni que se lean bien macros que no están en la lista de `reconocer.py`.

## 2. Decidir

Lo hace una persona, una vez, en la página de `clasificar`. Todo va a `decisiones.json`:

- Cada palabra es `corriente`, `concepto` o `conocido` (el lector ya lo sabe). Una palabra sin decidir bloquea.
- Cada concepto tiene sus sinónimos y el lugar donde se presenta. El programa propone uno (destacado, verbo de definición, entorno de definición o, si no hay nada, la primera aparición) y la persona lo confirma. Lo no confirmado se cuenta en el resumen.
- El lugar se guarda como cita literal única. Si el texto de alrededor cambia, el programa se para y pide señalarlo otra vez.

La página solo escucha en `127.0.0.1`, rechaza otros orígenes y no guarda si el texto o las decisiones han cambiado por otro lado.

## 3. Comprobar

| Regla | Nivel | Qué mira |
|---|---|---|
| `sin-decidir` | bloquea | palabra sin clasificar |
| `orden` | bloquea | se usa antes de presentarse, salvo que la oración remita con `\ref` a la sección donde se presenta |
| `retomar` | avisa | no reaparece en otro párrafo |
| `llegar` | avisa | no se usa en una raíz, ni en el párrafo que presenta algo que sí llega |
| `nuevo-al-final` | avisa | se presenta en las conclusiones |
| propias | a elegir | lo presentado en un sitio se usa en otro |
| `no-aparece` | avisa | concepto de la lista que no está en el texto |
| `excepcion-sobra` | bloquea | excepción que ya no hace falta |

Los títulos no cuentan como uso. Lo que va en fórmulas, tablas y código tampoco: el verificador dice cuántas veces pasa.

**Límites.** Que dos conceptos compartan párrafo no prueba que uno dependa del otro: `llegar` es una aproximación. Un sinónimo que nadie apunta no se detecta. Que la presentación explique bien el concepto lo juzga la persona.

## 4. Verificar

`verificar` no comparte código con el resto. Repasa huellas, posiciones, apariciones que falten de las formas citadas y los veredictos de `orden` y `retomar`. No repasa `llegar`, las reglas propias ni `sin-decidir`.

## 5. Símbolos

`simbolos` los lista con sus usos y su primera aparición. Los criterios no los usan todavía.
