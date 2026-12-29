# Spec: chejov

- **Estado:** programado (28-12-2026). Detecta los conceptos sin ayuda; corregirlos a mano es opcional.
- **Decisiones de Nacho:** repo aparte del TFG, sin IA (salvo la segunda opinión, que hay que pedir) y sin depender del formato; todo concepto se detecta solo y tiene que poder seguirse por el texto.

## 1. Reconocer (hecho)

1. Se lee todo el texto visible: prosa, títulos, pies, tablas, nodos de los dibujos, texto de las figuras y fórmulas. Se tapa con blancos, sin mover ninguna posición, lo que no se ve: comentarios, etiquetas, coordenadas y columnas. La bibliografía y los tramos de `[[fuera]]` tampoco se leen, y el informe lo dice.
2. Cada palabra cae en una sola clase: nominal, enlace, adverbio en -mente, cerrada o verbo. Una palabra desconocida es siempre nominal. Una forma verbal es nominal si en algún sitio lleva determinante o cifra delante.
3. Las fórmulas se parten en piezas. Cada letra, con su adorno (`\hat`, `\mathbf`…), es un símbolo por decidir; una orden que no esté en la lista de operadores, también. Las palabras de `\text`, `\operatorname` y `\mathrm` cuentan como palabras.
4. Los sintagmas son máximos: de nominal a nominal, con enlaces y adverbios en medio.

**Por qué se decide por palabras y no por frases.** Todo concepto de varias palabras contiene alguna palabra nominal. Si todas las nominales están clasificadas, un concepto solo se escapa si todas sus palabras se marcaron como corrientes. No depende de la frecuencia ni del formato.

**Se garantiza** (con pruebas): ninguna posición se mueve; toda palabra leída tiene una clase; toda nominal está en un sintagma; lo no ofrecido sale en `descartado.tsv`.

Un `$` sin pareja, una llave sin cerrar una fórmula con una línea en blanco o un `verbatim` paran la lectura. Un fichero incluido que no esté en la lista, también.

**No se garantiza:** que el diccionario acierte (un nombre que solo conste como verbo, sin determinante en todo el texto, va a `descartado.tsv`), ni que se lean bien macros que no están en la lista de `reconocer.py`.

**Lenguas y formatos.** Lo que depende de la lengua está en `idioma.py` (gallego, castellano e inglés) y el resto no la conoce. `revisar` pasa Word, Markdown, HTML, PDF o texto a un LaTeX sencillo; lo que no se puede leer (código, la bibliografía de un PDF) sale en el informe. Solo el gallego está medido contra etiquetas; castellano e inglés tienen pruebas y se han pasado sobre documentos reales, pero no hay una medida de su acierto.

## 2. Decidir

**Solo (por defecto).** Un concepto es lo que el texto trata como tal, y cada uno lleva sus pruebas:

- Grado A, se presenta: lo nombra («chámase X»), lo define («X é un…», «X, isto é,»), lo destaca, le da una sigla, o le pone nombre a un símbolo («tamaño $n$», «con $J$ a suma…», «sexa $x$», $x=\ldots$, $x\in\ldots$). Se le exigen todas las reglas.
- Grado B, es propio del texto pero nadie lo presenta: sale mucho más que en la lengua general (frecuencia aquí entre proporción de artículos de la Wikipedia que lo llevan) o es una expresión que se repite. Da el aviso `sin-presentar`.
- El resto se lista en el informe con su puntuación.

Medido sobre la memoria, tapando el destacado para que no hiciera trampa: encuentra 39 de los 59 términos que el autor destaca. Con el destacado, los 59, pero eso no mide nada, porque el destacado es una de las pistas. No se garantiza que coja todos.

**A mano (opcional).** Lo que diga la persona manda siempre. Con `--estricto` es la única fuente. Se hace en la página de `clasificar` y va a `decisiones.json`:

- Cada palabra es `corriente`, `concepto` o `conocido` (el lector ya lo sabe). Con `--estricto`, una palabra sin decidir bloquea.
- Cada concepto tiene sus sinónimos y el lugar donde se presenta. El programa propone uno (destacado, verbo de definición, entorno de definición o, si no hay nada, la primera aparición) y la persona lo confirma. Lo no confirmado se cuenta en el resumen.
- El lugar se guarda como cita literal única. Si el texto de alrededor cambia, el programa se para y pide señalarlo otra vez.

La página solo escucha en `127.0.0.1`, rechaza otros orígenes y no guarda si el texto o las decisiones han cambiado por otro lado.

## 3. Comprobar

Cada regla tiene un código fijo (`chejov/mensajes.py`).

| Regla | Nivel | Qué mira |
|---|---|---|
| `sin-decidir` | bloquea | palabra sin clasificar (solo con `--estricto`) |
| `sin-presentar` | avisa | parece un concepto y nadie lo presenta |
| `orden` | bloquea | se usa antes de presentarse, salvo que la oración remita con `\ref` a la sección donde se presenta, o que sea una fórmula explicada en su mismo párrafo. En un símbolo detectado solo, avisa |
| `sin-fundar` | avisa | afirmación sin ninguna prueba ni pista |
| `apoyo-flojo` | avisa | afirmación con una pista, pero sin prueba |
| `retomar` | avisa | no reaparece en otro párrafo |
| `llegar` | avisa | no se usa en una raíz, ni en el párrafo que presenta algo que sí llega |
| `nuevo-al-final` | avisa | se presenta en las conclusiones |
| propias | a elegir | lo presentado en un sitio se usa en otro |
| `no-aparece` | avisa | concepto de la lista que no está en el texto |
| `dudosa` | avisa | solo con `--opinion`: el modelo no está de acuerdo con la clase de la frase |
| `excepcion-sobra` | bloquea | excepción que ya no hace falta |

Los títulos no cuentan como uso; las tablas, las figuras y las fórmulas sí. Si `$n_A$` está en la lista, una $n$ con subíndice $A$ es `$n_A$` y no un uso de `$n$`.

**Límites.** Un mismo símbolo con dos significados no se detecta. Que dos conceptos compartan párrafo no prueba que uno dependa del otro: `llegar` es una aproximación. Un sinónimo que nadie apunta no se detecta. Que la presentación explique bien el concepto lo juzga la persona.

### Afirmaciones

Una afirmación es una oración con un verbo en forma personal que dice cómo es algo. Se apartan, y se cuentan en el informe, las preguntas, las definiciones, los supuestos, las notas del autor, lo que el texto dice de sí mismo y los pasos («úsase…»). En la duda, es afirmación.

- **Prueba:** una cita, una referencia a una tabla, figura, ecuación o teorema, una cifra calculada por el R del documento, una cifra que sale en una tabla o figura, o el pie de la propia figura.
- **Pista:** una razón en la misma frase («porque…»), una fórmula, una referencia a otra sección o una cita en el mismo párrafo.
- **Enlace:** «Por iso», «Isto», «É dicir»… al empezar heredan de la oración anterior del párrafo; un elemento de lista, de la frase que la abre.

Fundada es la que llega a una prueba siguiendo los enlaces. Es el mismo menor punto fijo que `llegar`, así que lo comprueba el mismo teorema de Lean. Las cifras escritas a mano que no salen en ninguna tabla ni figura se señalan.

Medido con 70 oraciones de la memoria etiquetadas antes de escribir las reglas: a la primera, encontró 36 de las 37 afirmaciones y marcó 17 de más. Tras corregir lo que enseñó esa muestra, 37 y 7, pero ya no es una medida limpia. No dice si la prueba demuestra lo que se afirma.

### Segunda opinión (opcional, apagada por defecto)

Con `--opinion`, un modelo local (multilingual-e5-base, MIT, commit y SHA-256 fijos) mira cada frase y dice cuánto cree que afirma algo. Las reglas deciden siempre: si no está de acuerdo con ellas y está seguro a más del 60 %, sale el aviso `dudosa` (CH11), y nada más cambia. El certificado sin esos avisos es idéntico, y una prueba lo comprueba.

Cada frase se mira sola y en la CPU: en el mismo ordenador da siempre lo mismo. Entre ordenadores distintos puede bailar el último decimal, así que esto queda fuera de lo que se garantiza. `entrenar.py` calcula los pesos (`datos/opinion.json`) con 600 frases etiquetadas, que no están en el repositorio.

Medido en documentos que no había visto, marca 37 de las 600 frases y en 22 la regla estaba mal. En 320 frases de resúmenes médicos en inglés (PubMed), marca 11 y en 10 la regla estaba mal. Se deja muchos errores sin marcar: las reglas fallan en 111 de las 600 y en 86 de las 320. El 60 % se eligió mirando estas mismas frases, y casi todas las etiquetas de las 600 las puso otro modelo, con revisión.

Se probó también juntar tres modelos y un analizador sintáctico (unos 3 GB): sus avisos aciertan más o menos lo mismo.

## 4. Verificar

`verificar` no comparte código con el resto. Repasa huellas, posiciones, el recorrido de cada afirmación hasta su prueba, apariciones que falten de las formas citadas y los veredictos de `orden` y `retomar`. No repasa `llegar`, las reglas propias ni `sin-decidir`.

## 5. Informe

`comprobar --informe` escribe un HTML: qué falla y por qué, con cada frase citada y su línea; el estado y el recorrido de todos los conceptos (dónde se presenta, por dónde pasa y cómo llega a la raíz); cada afirmación con su camino hasta la prueba; qué se ha leído, qué no y con qué motivo.

## 6. Definición formal

**Datos.** El documento es una sucesión ordenada de posiciones, $D$. La lectura asigna a cada posición una sola clase y saca una sucesión de piezas (palabras reducidas a su lema y símbolos). La detección automática o la persona aportan:

- $\delta$: piezas → {corriente, concepto, conocido};
- $C$, los conceptos, cada uno con sus formas (sucesiones de piezas);
- $\iota(c)$, la posición donde se presenta $c$.

De ahí se calcula $O(c)$, las posiciones donde aparece alguna forma de $c$. Con $\mathrm{par}(o)$ se escribe el párrafo de $o$, y $R$ son las raíces.

**Propiedades.**

1. Totalidad: $\delta$ está definida en toda pieza nominal y todo símbolo de $D$.
2. Orden: para todo $c$ y todo $o\in O(c)$ fuera de los títulos, $o\ge\iota(c)$, o la oración de $o$ remite a la sección de $\iota(c)$, o $o$ está en una fórmula y $\mathrm{par}(o)=\mathrm{par}(\iota(c))$.
3. Seguimiento: existe $o\in O(c)$, $o>\iota(c)$, con $\mathrm{par}(o)\ne\mathrm{par}(\iota(c))$.
4. Alcance: $c\in L$, donde $L$ es el menor conjunto que contiene los conceptos con alguna aparición en $R$ y, con cada $c$, todo $b$ con $O(b)\cap\mathrm{par}(\iota(c))\ne\emptyset$.

La 1 y la 2 bloquean; la 3 y la 4 avisan.

**Resultado.** Es un análisis estático: la 2 es la asignación definitiva de los compiladores y la 4, la alcanzabilidad de un recolector de basura. Dados $D$, $\delta$, $C$ e $\iota$, el resultado es único y se calcula siempre en tiempo finito. Es correcto respecto a esos datos: si $\delta$ o $\iota$ están mal, el resultado también.

**Qué no es.** No es una demostración: que el programa cumpla estas definiciones está probado con ejemplos, mutaciones y un verificador independiente (propiedades 2 y 3), no demostrado. Lo que sí está demostrado en Lean, en `nucleo/`, es la comprobación de las propiedades 2, 3 y 4, y que $O(c)$ es exacto: dadas las piezas y las formas, están todas las apariciones y ninguna de más (en las fórmulas, la forma más larga). Que algo sea un concepto o una afirmación no se puede demostrar: es un criterio, y se mide. Tampoco dice nada del significado de las frases.
