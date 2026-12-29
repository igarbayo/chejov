"""Everything that depends on the language: Galician, Spanish and English. The rest of the program does not know which one the text is in."""
import re
from collections import Counter
from dataclasses import dataclass, field

B = r"[\s\x01]"


@dataclass(frozen=True)
class Idioma:
    codigo: str
    marcas: frozenset     # palabras corrientes que solo existen en esta lengua: sirven para reconocerla
    enlace: frozenset     # enlazan dentro de un sintagma (artículos, preposiciones y sus contracciones)
    funcion: frozenset    # muy frecuentes que el diccionario da también como nombre («que», «son»…)
    encliticos: tuple
    deter: frozenset
    infinitivo: str       # lo que se añade a la raíz de un verbo con enclítico
    art: str              # artículos y partículas que pueden ir entre «chámase» y el término
    antes: re.Pattern     # lo nombra: el término va detrás
    despues: re.Pattern   # lo define: el término va delante
    sexa: re.Pattern
    abreviatura: frozenset
    conjuncion: frozenset # «precisión e sensibilidade» son dos conceptos, no uno
    generica: frozenset   # ninguna expresión que las lleve es un concepto
    aposicion: re.Pattern # «con $J$ a suma dos cadrados»: el nombre del símbolo va detrás
    presenta: re.Pattern
    plural: str
    adverbio: str
    define: re.Pattern    # desde aquí: por qué una oración no es una afirmación. Se mira en minúsculas
    supon: re.Pattern
    indirecta: re.Pattern
    propio: re.Pattern
    informa: re.Pattern   # «este estudo amosa que…»: habla del texto, pero afirma algo
    paso: re.Pattern      # «úsase…», «we use…»: lo que hace el autor
    resulta: re.Pattern   # con la misma forma, pero dicen lo que pasa
    previa: re.Pattern    # lo que va delante de la oración principal: «dado que…,», «tendo en conta…,»
    somos: re.Pattern     # «temos», «podemos»: primera persona del plural, pero no es un paso
    cuanto: re.Pattern
    tipos: tuple
    hereda: re.Pattern
    razon: re.Pattern
    miles: str = "."      # separador de miles
    solo_art: re.Pattern = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "solo_art", re.compile(r"^[\s\x00\x01]*" + self.art + "$", re.I))


def p(*xs) -> re.Pattern:
    return re.compile("".join(xs), re.I)


def palabras(s: str) -> frozenset:
    return frozenset(s.split())


ART_GL = r"(?:(?:o|a|os|as|un|unha|uns|unhas|ao|á|do|da|de|como|por|lle|lles)\s+)*"
GL = Idioma(
    codigo="gl",
    marcas=palabras("unha non coa coas ao aos dos das do é máis tamén cando ou nas pola polo na no unhas isto son entón só"),
    enlace=palabras("""de do da dos das dun dunha duns dunhas con co coa cos coas cun cunha cuns cunhas en no
        na nos nas nun nunha nuns nunhas a o as os ao á aos ás por polo pola polos polas para e ou"""),
    funcion=palabras("non son só xa pero é ser está están moi máis menos"),
    encliticos=tuple("se nse lo la los las no na nos nas o a os as lle lles".split()),
    deter=palabras("""o a os as un unha uns unhas do da dos das no na nos nas ao á aos ás co coa cos coas polo
        pola dun dunha nun nunha cun cunha este esta ese esa cada de"""),
    infinitivo="r", art=ART_GL,
    antes=p(r"(?:chám[ae]\w*|chama\w*|denomín\w*|denominad\w+|defín\w*|coñéce\w*|coñecid\w+|enténdese|introdúce\w*|preséntase"
            r"|recibe o nome|dise|dinse)(?:-?(?:se|lle|lles))?", B, "+", ART_GL, "$"),
    despues=p("^", B, r"*(?:(?:é|son)\s+(?:un|unha|uns|unhas)\b|(?:denomín|defín|chám)\w+|consiste en\b|,\s*(?:isto é|é dicir)\b)"),
    sexa=p(r"\b(?:sexan?|denót\w+|escríb\w+|chám\w+)\b[^.;,]*$"),
    abreviatura=palabras("sec fig ec cap ex alg prop táb páx pp ed vol núm"),
    conjuncion=palabras("e ou"),
    generica=palabras("""ten teñen queda quedan deixa vai fai pode debe un dous dúas tres catro cinco seis sete oito nove dez
        primeiro segundo terceiro último único mesmo outro maior menor mellor peor propio distinto partir resto"""),
    aposicion=p("^", B, r"*(?:,?\s*(?:que\s+)?(?:é|son|indica|denota|representa|mide|conta)", B, r"+|(?:,\s*)?(?=(?:o|a|os|as|un|unha)\s))"
                r"(?:o|a|os|as|un|unha|cantos|cantas|cal)?", B, r"*[^\W\d_]{3,}"),
    presenta=p(r"\b(?:onde|con|sendo|e|aquí|sexan?)", B, r"*$|,\s*$"),
    plural="s", adverbio="mente",
    define=p(r"\b(?:chám[ae]\w*|chamad[oa]s?|denomín\w+|denominad[oa]s?|defín\w+|recibe o nome|enténdese por|coñécese como|escríbese"
             r"|denót\w+|denota\w*)\b|^\W*(?:onde|sendo)\b|^\W*sexan?\b"
             r"|^(?:[^,]{1,40}, )?unha? [^,.;]{1,60} é unha? "
             r"|^[^,.;:]{1,80} (?:é|son) (?:unha?s? )?(?:tipos?|clases?|formas?|grupos?|familias?|ramas?) (?:de|con) "),
    supon=p(r"\b(?:sup[oó]n\w*|supoñ\w+|asúm\w+|asum(?:imos|ese|indo)|a hipótese é)\b"),
    indirecta=p(r"\bé se\b"),
    propio=p(r"\b(?:n?est[ea] (?:capítulo|sección|apartado|traballo|memoria|anexo|tf[gm])|(?:o|a|no|na) (?:capítulo|sección|anexo)"
             r"(?: seguinte| anterior|\W+$|\W+\()|a continuación(?! d)|máis adiante|imos ver)\b"),
    informa=p(r"\b(?:amos\w+|mostr\w+|demostr\w+|demóstr\w+|suxir\w+|suxír\w+|indica\w*|indíc\w+|confirm\w+|conclú\w+|conclu\w+|atop\w+"
              r"|atóp\w+|observ\w+|obsérv\w+|comprob\w+|comprób\w+|revel\w+|conseg\w+|compr\w+|vemos|vese|ver(?: tamén)?)\s+que\b"),
    paso=p(r"^(?:\w*[áéíóú]\w*(?:se|nse)|\w*(?:anse|ense|inse|rase|arase))$|\bfo(?:i|ron) (?:necesario )?(?:implementad|calculad|adestrad|axustad|calcular|axustar|adestrar)"),
    resulta=p(r"^(?:obsérv|ve|vén|apréci|redúc|estabilíz|mantén|mante|débe|debe|correspónd|comprób|demóstr|próba|sábe|anúl|cúmpre|perd|pérd"
              r"|convért|parec|compórt|relación|basea|basé|producí?|prodúc|acad|superpoñ|sitú|concentr|pód|fundament|caracteriz|distíng|compón|adoit|reflíct)"),
    previa=p(r"^\W*(?:(?:polo tanto|ademais|por iso|en definitiva|agora|despois|logo|así), )?(?:dado que|xa que|posto que|como|se|cando|para|tendo en conta|unha vez)\b[^,;:]*,"),
    somos=p(r"^(?:te[mñr]|sent|sab|deb|viv|som|sexam|est[ai]|h[ae]|ve[mr]|coñec|necesit|cre)"),
    cuanto=p(r"\d+(?:(?:\{,\}|[.,])\d+)|\d\W{0,6}%|\d\s*veces|\b(?:metade|terzo|cuarto|dobre|triplo|maioría)\b"),
    tipos=(
        ("cause", p(r"\b(?:porque|xa que|debido a|por iso|polo tanto|por tanto|en consecuencia|provoca\w*|causa\w*|fai que|fan que|así que|grazas a|débese a|déb\w+ a)\b")),
        ("comparison", p(r"\b(?:máis|menos|maior(?:es)?|menor(?:es)?|mellor(?:es)?|peor(?:es)?|supera\w*|igual(?:es)?|semellante\w*|parecid\w+|coincide\w*|distint\w+)\b")),
        ("generalization", p(r"\b(?:sempre|nunca|tod[oa]s?|ningún|ningunha|calquera|nada|só|únic[oa]s?|adoita\w*|habitual\w*|case)\b")),
        ("judgement", p(r"\b(?:bo|boa|bos|boas|ben|mal|important\w+|relevante\w*|axeitad\w+|adecuad\w+|convén|cómpre|hai que|recoméndase|limitación\w*|vantaxe\w*|inconveniente\w*|útil|útiles|suficiente\w*)\b")),
    ),
    hereda=p(r"^\W*(?:e |pero |mais )?(?:por iso|polo tanto|por tanto|en consecuencia|así|logo|de aí|é dicir|isto|iso|este|esta|estes|estas|ese|esa|eses|esas"
             r"|ambos|ambas|neste caso|nese caso|con isto|con est[ea]s?|dest[ea]s? \w+|de feito|en concreto|por exemplo)\b"),
    razon=p(r"\b(?:porque|xa que|posto que|dado que|debido a|pois)\b|^\W*como\b[^.]*,"),
)

ART_ES = r"(?:(?:el|la|los|las|un|una|unos|unas|al|del|de|como|por|le|les|a)\s+)*"
ES = Idioma(
    codigo="es",
    marcas=palabras("una con del el los las es más también cuando y pero entre muy está son hay sin esto unas entonces sólo"),
    enlace=palabras("de del con en a al el la los las lo por para y e o u un una unos unas"),
    funcion=palabras("no son solo sólo ya pero es ser está están muy más menos sin sobre entre como cada se"),
    encliticos=tuple("se nse lo la los las le les".split()),
    deter=palabras("el la los las un una unos unas del al este esta ese esa cada de su sus"),
    infinitivo="r", art=ART_ES,
    antes=p(r"(?:llam[aáo]\w*|denomin\w+|defin[ei]\w*|conoc\w+ como|entiende por|recibe el nombre|introduc\w+|se dice)(?:se|le|les)?",
            B, "+", ART_ES, "$"),
    despues=p("^", B, r"*(?:(?:es|son)\s+(?:un|una|unos|unas)\b|se (?:denomina|define|llama)n?\b|consisten? en\b|,\s*(?:esto es|es decir|o sea)\b)"),
    sexa=p(r"\b(?:sean?|denot\w+|escrib\w+|llam\w+)\b[^.;,]*$"),
    abreviatura=palabras("sec fig ec cap ej alg prop tab pág pp ed vol núm"),
    conjuncion=palabras("y e o u"),
    generica=palabras("""tiene tienen queda quedan deja va hace puede debe un dos tres cuatro cinco seis siete ocho nueve diez
        primero segundo tercero último único mismo otro mayor menor mejor peor propio distinto partir resto"""),
    aposicion=p("^", B, r"*(?:,?\s*(?:que\s+)?(?:es|son|indica|denota|representa|mide|cuenta)", B, r"+|(?:,\s*)?(?=(?:el|la|los|las|un|una)\s))"
                r"(?:el|la|los|las|un|una|cuántos|cuántas)?", B, r"*[^\W\d_]{3,}"),
    presenta=p(r"\b(?:donde|con|siendo|y|aquí|sean?)", B, r"*$|,\s*$"),
    plural="s", adverbio="mente",
    define=p(r"\b(?:se llaman?|llamad[oa]s?|llamamos|se denominan?|denominad[oa]s?|se define\w*|definimos|recibe el nombre|dec?i(?:mos|remos) que|se dice que es|se entiende por|se conoce como"
             r"|se escribe|denota\w*)\b|^\W*(?:donde|siendo)\b|^\W*sean?\b"
             r"|^(?:[^,]{1,40}, )?una? [^,.;]{1,60} es una? "
             r"|^[^,.;:]{1,80} (?:es|son) (?:un[oa]?s? )?(?:tipos?|clases?|formas?|grupos?|familias?|ramas?) (?:de|con) "),
    supon=p(r"\b(?:sup[oó]n\w*|supuest\w+|se asume\w*|asumimos|la hipótesis es)\b"),
    indirecta=p(r"\bes si\b"),
    propio=p(r"\b(?:est[ea] (?:capítulo|tema|sección|apartado|trabajo|memoria|anexo|artículo|documento|informe|estudio)|(?:el|la) (?:capítulo|sección|anexo)"
             r"(?: siguiente| anterior|\W+$|\W+\()|a continuación(?! d)|más adelante|vamos a ver)\b"),
    informa=p(r"\b(?:muestr\w+|mostr\w+|demostr\w+|demuestr\w+|sugier\w+|indica\w*|confirm\w+|conclu\w+|encontr\w+|observ\w+"
              r"|comprob\w+|comprueb\w+|revel\w+|conseg\w+|vemos|ve|ver(?: también)?)\s+que\b"),
    # Solo verbos de lo que hace quien escribe: «se encuentra», «se caracteriza» o «se puede ver» dicen cómo es algo.
    paso=p(r"\bse (?:h[ae]n? |va a |van a )?(?:us|utiliz|emple|ajust|eleg|elig|escog|calcul|compar|divid|mid|med|repit|repet|entren|estim|aplic|constru|obtuv|obtendr"
           r"|estudi|analiz|present|muestr|mostr|describ|explic|consider|toma|tomó|recog|recopil|selecc|gener|simul|implement|evalú|evalu|inclu|elimin|realiz|hace una|hizo)\w*"
           r"|\bvamos a (?!ver\b)|\bhemos (?:emplead|utilizad|usad|calculad|considerad|definid|obtenid|ajustad)o\b"
           r"|^\W*(?:usamos|utilizamos|ajustamos|elegimos|calculamos|comparamos|dividimos|medimos|repetimos)\b"),
    resulta=p(r"(?!)"),
    previa=p(r"^\W*(?:(?:por tanto|por lo tanto|además|por eso|en definitiva|ahora|después|luego|así), )?(?:dado que|ya que|puesto que|como|si|cuando|para|teniendo en cuenta|una vez)\b[^,;:]*,"),
    somos=p(r"^(?:ten|sent|sab|deb|viv|som|seam|est[aá]|h[ae]|ve[mr]|conoc|necesit|cre)"),
    cuanto=p(r"\d+(?:(?:\{,\}|[.,])\d+)|\d\W{0,6}%|\d\s*veces|\b(?:mitad|tercio|cuarto|doble|triple|mayoría)\b"),
    tipos=(
        ("cause", p(r"\b(?:porque|ya que|debido a|por eso|por lo tanto|por tanto|en consecuencia|provoca\w*|causa\w*|hace que|hacen que|así que|gracias a|se deben? a)\b")),
        ("comparison", p(r"\b(?:más|menos|mayor(?:es)?|menor(?:es)?|mejor(?:es)?|peor(?:es)?|supera\w*|igual(?:es)?|semejante\w*|parecid\w+|coincide\w*|distint\w+)\b")),
        ("generalization", p(r"\b(?:siempre|nunca|tod[oa]s?|ningún|ninguna|cualquier\w*|nada|s[oó]lo|únic[oa]s?|suele\w*|habitual\w*|casi)\b")),
        ("judgement", p(r"\b(?:buen\w*|bien|mal\w?|important\w+|relevante\w*|adecuad\w+|conviene|hay que|se recomienda|limitación\w*|limitaciones|ventaja\w*|inconveniente\w*|útil|útiles|suficiente\w*)\b")),
    ),
    hereda=p(r"^\W*(?:y |pero )?(?:por eso|por lo tanto|por tanto|en consecuencia|así|luego|de ahí|es decir|esto|eso|este|esta|estos|estas|ese|esa|esos|esas"
             r"|ambos|ambas|en este caso|en ese caso|con esto|con est[ao]s?|de hecho|en concreto|por ejemplo)\b"),
    razon=p(r"\b(?:porque|ya que|puesto que|dado que|debido a|pues)\b|^\W*como\b[^.]*,"),
)

ART_EN = r"(?:(?:the|a|an|as|by|to|be|so-called)\s+)*"
EN = Idioma(
    codigo="en",
    marcas=palabras("the of and is to that are with this we which was were from by not it be"),
    enlace=palabras("of the a an for in on with by to and or from at"),
    funcion=palabras("""can will may might must does do should could would like near up down no not s t don doesn isn aren ve re ll d
        one two three four five six seven eight nine ten i well still even just while more most less least
        is are was were be been being has have had"""),
    encliticos=(), deter=palabras("the a an each every its their our"),
    infinitivo="", art=ART_EN,
    antes=p(r"(?:called|calls?|termed|known as|named|referred to as|refer to(?: this| it)? as|defined?|denoted? by|introduces?)", B, "+", ART_EN, "$"),
    despues=p("^", B, r"*(?:(?:is|are)\s+(?:a|an|the)\b|(?:is|are) (?:called|defined|known)\b|refers? to\b|consists? of\b|,\s*(?:that is|i\.e\.)"
              r"|,\s*(?:defined|also known) as\b)"),
    sexa=p(r"\b(?:let|denote|denotes|denoted|write|call)\b[^.;,]*$"),
    abreviatura=palabras("sec fig eq ch eg ie alg prop tab pp ed vol no al et etc vs"),
    conjuncion=palabras("and or"),
    generica=palabras("""first second third last same other own different rest such way make made use used using see given
        larger smaller better worse best worst many much few new"""),
    aposicion=p("^", B, r"*(?:,?\s*(?:is|are|denotes?|represents?|indicates?|measures?|counts?)", B, r"+|(?:,\s*)?(?=(?:the|a|an)\s))"
                r"(?:the|a|an|how)?", B, r"*[^\W\d_]{3,}"),
    presenta=p(r"\b(?:where|with|and|here|let)", B, r"*$|,\s*$"),
    plural="s", adverbio="ly",
    define=p(r"\b(?:(?:is|are|be) (?:called|termed|named|defined|denoted|known as|referred to as)|we (?:call|define|denote|write)|denotes?|refers to)\b"
             r"|^\W*where\b|^\W*let\b"
             r"|^(?:[^,]{1,40}, )?an? [^,.;]{1,60} is an? "
             r"|^[^,.;:]{1,80} (?:is|are) (?:an? )?(?:types?|kinds?|forms?|groups?|family|families|class|classes|branch|branches) of "
             r"|\b(?:primary|secondary|main) (?:outcomes?|end ?-?points?)(?: \w+)? (?:was|were|is|are|included?)\b"),
    supon=p(r"\b(?:suppose|assum\w+|the hypothesis is)\b"),
    indirecta=p(r"\b(?:is|are) whether\b"),
    propio=p(r"\b(?:this (?:chapter|section|paper|article|work|appendix|thesis|document|report|study)|the (?:next|previous|following) (?:chapter|section)"
             r"|the (?:\w+ )?(?:aims?|objectives?|purpose|goals?) (?:of (?:this|the|our)|was|were|is)\b"
             r"|(?:chapter|section|appendix) \w+ (?:describes|presents|introduces|discusses|gives)|in what follows|as follows)\b"
             r"|^\W*(?:(?:objectives?|aims?|purpose)\W+)?to (?:evaluate|compare|determine|assess|investigate|examine|study|explore|observe|test|identify|analy[sz]e|estimate|describe|develop|establish|characteri[sz]e)\b(?![^.]*, \w+(?: \w+)? (?:is|are|has|have)\b)"),
    informa=p(r"\b(?:show(?:s|n|ed)?|demonstrat\w+|reveal\w*|suggest\w*|indicat\w+|confirm\w*|conclud\w+|estimat\w+|find|found|observed?|report(?:s|ed)?"
              r"|prove[sdn]?|highlights?|illustrates?|provides?|establish\w*|see) (?:that|a|an|the|how)\b"),
    paso=p(r"\bwe (?:then |also |both |\w+ly |first |now |will |shall |do not |did not )?(?:use|fit|choose|compute|train|split|select|measure|repeat|consider|compare|apply|run|evaluate|report|take|set|add"
           r"|begin|begun|began|obtain|emulate|study|highlight|address|prioritize|establish|discuss|describe|present|introduce|derive|construct|build|sample|simulate|estimate|focus"
           r"|obtained|studied|addressed|established|discussed|described|presented|introduced|derived|constructed|built|sampled|simulated|estimated|focused|used|fitted|chose|computed|trained|selected|measured|repeated|considered|compared|applied|ran|evaluated|reported|took|added|conducted|performed|analy[sz]ed|examined|investigated|assessed|tested|hypothesi[sz]ed|aimed?|sought|designed|enrolled|assigned|allocated|collected|developed)\b"
           r"|\bwere (?:then |also |\w+ly )?(?:assigned|allocated|enrolled)\b"
           r"|\b(?:was|were) (?:then |also |both |\w+ly )?(?:computed|fitted|chosen|used|trained|selected|measured|repeated|collected|split|applied|evaluated|obtained|simulated|modell?ed|implemented|performed|conducted|recruited|invited|randomi[sz]ed|excluded|assessed|administered|calculated|determined|divided|analy[sz]ed|examined|asked|monitored"
           r"|stratified|blinded|masked|repeated|investigated|tested|studied|adopted|undertaken|prescribed|delivered|interviewed|carried out|defined|recorded|compared|developed|classified|categori[sz]ed|taken)\b"),
    resulta=p(r"(?!)"),
    previa=p(r"^\W*(?:(?:therefore|moreover|furthermore|thus|then|now|finally), )?(?:since|because|as|if|when|while|to|given|after|once|for|in)\b[^,;:]*,"),
    somos=p(r"(?!)"),
    cuanto=p(r"\d+(?:[.,]\d+)|\d\W{0,6}%|\d\s*times|\b(?:half|third|quarter|twice|double|triple|majority|most of)\b"),
    tipos=(
        ("cause", p(r"\b(?:because|since|due to|therefore|thus|hence|consequently|causes?|caused|leads? to|makes? it|so that|thanks to|as a result)\b")),
        ("comparison", p(r"\b(?:more|less|fewer|greater|smaller|larger|higher|lower|better|worse|best|worst|outperforms?|exceeds?|equal|similar|than|different)\b")),
        ("generalization", p(r"\b(?:always|never|all|every|none|any|nothing|only|unique|usually|typically|generally|almost|no)\b")),
        ("judgement", p(r"\b(?:good|(?<!as )well|bad|important|relevant|suitable|appropriate|should|recommended|limitations?|advantages?|drawbacks?|useful|sufficient|crucial|significant)\b")),
    ),
    hereda=p(r"^\W*(?:and |but )?(?:therefore|thus|hence|consequently|so|then|that is|this|these|those|such|both|in this case|in that case|with this|in fact|for example|as a result|it)\b"),
    razon=p(r"\b(?:because|since|given that|due to)\b|^\W*as\b[^.]*,"),
    miles=",",
)
IDIOMAS = {x.codigo: x for x in (GL, ES, EN)}


def reconocer(texto: str) -> str | None:
    """The language with the most common words of its own. If there is no clear winner, none: the person has to say it."""
    c = Counter(re.findall(r"[^\W\d_]+", texto.lower()))
    v = sorted(((sum(c[w] for w in x.marcas), k) for k, x in IDIOMAS.items()), reverse=True)
    return v[0][1] if v[0][0] >= 3 and v[0][0] >= 1.3 * v[1][0] else None
