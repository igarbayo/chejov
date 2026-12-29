# Por qué esta licencia

chejov se publica con **AGPL-3.0-or-later** (GNU Affero General Public License, versión 3 o posterior).

## Qué permite y qué pide

Cualquiera puede usarlo, estudiarlo, cambiarlo y compartirlo, también para ganar dinero. A cambio, quien distribuya una versión modificada tiene que publicarla con la misma licencia, y quien la ofrezca como servicio por internet tiene que dar su código a los usuarios. Por ejemplo:

- Una estudiante lo pasa por su tesis: no tiene que publicar nada. La licencia cubre el programa, no los textos que revisa ni los informes que salen.
- Una empresa lo mejora y lo ofrece en una web de pago: puede, pero tiene que publicar sus cambios.

Se entrega sin garantías.

## Por qué no otra

- **MIT, BSD o Apache-2.0** dejarían cerrar una versión mejorada. En una herramienta que presume de poder comprobarse, no tendría sentido.
- **GPL-3.0** dejaría hacerlo si solo se ofrece por internet, y una web donde subes tu documento es la forma más fácil de reutilizar esto.

Como el autor es uno solo, siempre puede pasar a una licencia más abierta. Al revés, lo ya publicado con MIT se queda con MIT.

## Lo que usa de otros

| Qué | Licencia | Va en el repositorio |
|---|---|---|
| Recuentos de palabras de la Wikipedia (`datos/referencia/`) | CC BY-SA 4.0 | sí |
| Diccionario gallego de FreeLing | CC BY-SA 3.0 | no, se descarga |
| Diccionario castellano de FreeLing | LGPL-LR | no, se descarga |
| Diccionario inglés de FreeLing | AGPL, la general de FreeLing | no, se descarga |
| Modelo multilingual-e5-base (solo con `--opinion`) | MIT | no, se descarga |
| PyTorch y Transformers (solo con `--opinion`) | BSD-3-Clause y Apache-2.0 | no, los instala el usuario |
| scikit-learn y NumPy (solo para recalcular los pesos) | BSD-3-Clause | no, los instala el usuario |
| pandoc y pdftotext | GPL | no, se llaman como programas aparte |
| Lean 4 | Apache-2.0 | no, se llama como programa aparte |

Las licencias de los diccionarios salen del fichero `COPYING` de FreeLing, en el mismo commit que descarga `chejov/diccionario.py`.

Los recuentos de la Wikipedia son datos propios hechos a partir de sus artículos, y se comparten con su misma licencia. Conviven con el programa, pero no pasan a ser AGPL.

**Ojo si algún día se reparte todo junto.** Hoy cada usuario descarga los diccionarios de su origen. Un instalador que los lleve dentro tendría que incluir también sus licencias y sus autores.
