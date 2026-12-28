# chejov

Comprueba, en un documento LaTeX, que cada concepto se presenta antes de usarse y se retoma después (la pistola de Chéjov). Sin IA al ejecutarse: mismo texto y misma lista, mismo resultado.

Está hecho el reconocedor. La lista de decisiones y la comprobación están especificadas en `SPEC.md`, sin programar.

```
py -3 -m chejov.diccionario                                  # una vez: descarga el diccionario, con commit y SHA-256 fijos
py -3 -m chejov.lista capitulo1.tex capitulo2.tex --salida local/doc
py -3 -m unittest discover -s tests -t .
```

Los ficheros se pasan en orden de lectura. Python 3.12, sin dependencias. El diccionario gallego es el de [FreeLing](https://github.com/TALP-UPC/FreeLing); no se distribuye aquí (`datos/gl/` está en `.gitignore`).
