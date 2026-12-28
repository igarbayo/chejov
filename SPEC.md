# Spec: chejov

- **Estado:** programado (28-12-2026). Falta que Nacho clasifique las palabras; hasta entonces no hay resultado sobre la memoria.
- **Decisiones de Nacho:** repo aparte del TFG, sin IA, y la lista de conceptos se clasifica a mano una vez.

## 1. Reconocer (hecho)

1. Se lee todo el texto visible: prosa, títulos, pies, tablas, nodos de los dibujos, texto de las figuras y fórmulas. Se tapa con blancos, sin mover ninguna posición, lo que no se ve: comentarios, etiquetas, coordenadas y columnas. La bibliografía y los tramos de `[[fuera]]` tampoco se leen, y el informe lo dice.
2. Cada palabra cae en una sola clase: nominal, enlace, adverbio en -mente, cerrada o verbo. Una palabra desconocida es siempre nominal. Una forma verbal es nominal si en algún sitio lleva determinante o cifra delante.
3. Las fórmulas se parten en piezas. Cada letra, con su adorno (`\hat`, `\mathbf`…), es un símbolo por decidir; una orden que no esté en la lista de operadores, también. Las palabras de `\text`, `\operatorname` y `\mathrm` cuentan como palabras.
4. Los sintagmas son máximos: de nominal a nominal, con enlaces y adverbios en medio.

**Por qué se decide por palabras y no por frases.** Todo concepto de varias palabras contiene alguna palabra nominal. Si todas las nominales están clasificadas, un concepto solo se escapa si todas sus palabras se marcaron como corrientes. No depende de la frecuencia ni del formato.

**Se garantiza** (con pruebas): ninguna posición se mueve; toda palabra leída tiene una clase; toda nominal está en un sintagma; lo no ofrecido sale en `descartado.tsv`.

Un `$` sin pareja, una llave sin cerrar una fórmula con una línea en blanco o un `verbatim` paran la lectura. Un fichero incluido que no esté en la lista, también.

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

Los títulos no cuentan como uso; las tablas, las figuras y las fórmulas sí. Si `$n_A$` está en la lista, una $n$ con subíndice $A$ es `$n_A$` y no un uso de `$n$`.

**Límites.** Un mismo símbolo con dos significados no se detecta. Que dos conceptos compartan párrafo no prueba que uno dependa del otro: `llegar` es una aproximación. Un sinónimo que nadie apunta no se detecta. Que la presentación explique bien el concepto lo juzga la persona.

## 4. Verificar

`verificar` no comparte código con el resto. Repasa huellas, posiciones, apariciones que falten de las formas citadas y los veredictos de `orden` y `retomar`. No repasa `llegar`, las reglas propias ni `sin-decidir`.

## 5. Informe

`comprobar --informe` escribe un HTML: qué falla y por qué, con cada frase citada y su línea; el estado de todos los conceptos; qué se ha leído, qué no y con qué motivo.

## 6. Definición formal

**Datos.** El documento es una sucesión ordenada de posiciones, $D$. La lectura asigna a cada posición una sola clase y saca una sucesión de piezas (palabras reducidas a su lema y símbolos). La persona aporta:

- $\delta$: piezas → {corriente, concepto, conocido};
- $C$, los conceptos, cada uno con sus formas (sucesiones de piezas);
- $\iota(c)$, la posición donde se presenta $c$.

De ahí se calcula $O(c)$, las posiciones donde aparece alguna forma de $c$. Con $\mathrm{par}(o)$ se escribe el párrafo de $o$, y $R$ son las raíces.

**Propiedades.**

1. Totalidad: $\delta$ está definida en toda pieza nominal y todo símbolo de $D$.
2. Orden: para todo $c$ y todo $o\in O(c)$ fuera de los títulos, $o\ge\iota(c)$, o la oración de $o$ remite a la sección de $\iota(c)$.
3. Seguimiento: existe $o\in O(c)$, $o>\iota(c)$, con $\mathrm{par}(o)\ne\mathrm{par}(\iota(c))$.
4. Alcance: $c\in L$, donde $L$ es el menor conjunto que contiene los conceptos con alguna aparición en $R$ y, con cada $c$, todo $b$ con $O(b)\cap\mathrm{par}(\iota(c))\ne\emptyset$.

La 1 y la 2 bloquean; la 3 y la 4 avisan.

**Resultado.** Es un análisis estático: la 2 es la asignación definitiva de los compiladores y la 4, la alcanzabilidad de un recolector de basura. Dados $D$, $\delta$, $C$ e $\iota$, el resultado es único y se calcula siempre en tiempo finito. Es correcto respecto a esos datos: si $\delta$ o $\iota$ están mal, el resultado también.

**Qué no es.** No es una demostración: que el programa cumpla estas definiciones está probado con ejemplos, mutaciones y un verificador independiente (propiedades 2 y 3), no demostrado. Lo que sí está demostrado en Lean, en `nucleo/`, es la comprobación de las propiedades 2, 3 y 4 a partir de los datos ya extraídos. Tampoco dice nada del significado de las frases.
