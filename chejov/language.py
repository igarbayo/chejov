"""Everything that depends on the language: Galician, Spanish and English. The rest of the program does not know which one the text is in."""
import re
from collections import Counter
from dataclasses import dataclass, field

B = r"[\s\x01]"


@dataclass(frozen=True)
class Language:
    """What the rules need to know about a language. The rest of the code only uses these fields."""

    code: str
    markers: frozenset     # common words that only exist in this language: used to detect it
    links: frozenset     # they link inside a phrase (articles, prepositions and their contractions)
    function_words: frozenset    # very frequent ones that the dictionary also lists as nouns («que», «son»…)
    enclitics: tuple
    determiners: frozenset
    infinitive: str       # what is added to the root of a verb with an enclitic
    articles: str              # articles and particles that can go between «chámase» (is called) and the term
    before: re.Pattern     # names it: the term goes after
    after: re.Pattern   # defines it: the term goes before
    let_be: re.Pattern
    abbreviations: frozenset
    conjunctions: frozenset # "precision and sensitivity" are two concepts, not one
    generic: frozenset   # no expression that contains them is a concept
    apposition: re.Pattern # "with $J$ the sum of squares": the name of the symbol goes after
    introduces: re.Pattern
    plural: str
    adverb_suffix: str
    defines: re.Pattern    # from here on: why a sentence is not a claim. Matched in lower case
    supposes: re.Pattern
    indirect: re.Pattern
    self_reference: re.Pattern
    informs: re.Pattern   # "this study shows that…": it talks about the text, but claims something
    step: re.Pattern      # «úsase…», "we use…": what the author does
    happens: re.Pattern   # same form, but they say what happens
    leading_clause: re.Pattern    # what goes before the main clause: "given that…,", "taking into account…,"
    we_state: re.Pattern     # «temos» (we have), «podemos» (we can): first person plural, but not a step
    quantity: re.Pattern
    types: tuple
    inherits: re.Pattern
    reasons: re.Pattern
    thousands: str = "."      # thousands separator
    only_articles: re.Pattern = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "only_articles", re.compile(r"^[\s\x00\x01]*" + self.articles + "$", re.I))


def p(*xs) -> re.Pattern:
    """Joins the parts into one pattern that ignores case."""
    return re.compile("".join(xs), re.I)


def words(s: str) -> frozenset:
    return frozenset(s.split())


ART_GL = r"(?:(?:o|a|os|as|un|unha|uns|unhas|ao|á|do|da|de|como|por|lle|lles)\s+)*"
GL = Language(
    code="gl",
    markers=words("unha non coa coas ao aos dos das do é máis tamén cando ou nas pola polo na no unhas isto son entón só"),
    links=words("""de do da dos das dun dunha duns dunhas con co coa cos coas cun cunha cuns cunhas en no
        na nos nas nun nunha nuns nunhas a o as os ao á aos ás por polo pola polos polas para e ou"""),
    function_words=words("non son só xa pero é ser está están moi máis menos"),
    enclitics=tuple("se nse lo la los las no na nos nas o a os as lle lles".split()),
    determiners=words("""o a os as un unha uns unhas do da dos das no na nos nas ao á aos ás co coa cos coas polo
        pola dun dunha nun nunha cun cunha este esta ese esa cada de"""),
    infinitive="r", articles=ART_GL,
    before=p(r"(?:chám[ae]\w*|chama\w*|denomín\w*|denominad\w+|defín\w*|coñéce\w*|coñecid\w+|enténdese|introdúce\w*|preséntase"
            r"|recibe o nome|dise|dinse)(?:-?(?:se|lle|lles))?", B, "+", ART_GL, "$"),
    after=p("^", B, r"*(?:(?:é|son)\s+(?:un|unha|uns|unhas)\b|(?:denomín|defín|chám)\w+|consiste en\b|,\s*(?:isto é|é dicir)\b)"),
    let_be=p(r"\b(?:sexan?|denót\w+|escríb\w+|chám\w+)\b[^.;,]*$"),
    abbreviations=words("sec fig ec cap ex alg prop táb páx pp ed vol núm"),
    conjunctions=words("e ou"),
    generic=words("""ten teñen queda quedan deixa vai fai pode debe un dous dúas tres catro cinco seis sete oito nove dez
        primeiro segundo terceiro último único mesmo outro maior menor mellor peor propio distinto partir resto"""),
    apposition=p("^", B, r"*(?:,?\s*(?:que\s+)?(?:é|son|indica|denota|representa|mide|conta)", B, r"+|(?:,\s*)?(?=(?:o|a|os|as|un|unha)\s))"
                r"(?:o|a|os|as|un|unha|cantos|cantas|cal)?", B, r"*[^\W\d_]{3,}"),
    introduces=p(r"\b(?:onde|con|sendo|e|aquí|sexan?)", B, r"*$|,\s*$"),
    plural="s", adverb_suffix="mente",
    defines=p(r"\b(?:chám[ae]\w*|chamad[oa]s?|denomín\w+|denominad[oa]s?|defín\w+|recibe o nome|enténdese por|coñécese como|escríbese"
             r"|denót\w+|denota\w*)\b|^\W*(?:onde|sendo)\b|^\W*sexan?\b"
             r"|^(?:[^,]{1,40}, )?unha? [^,.;]{1,60} é unha? "
             r"|^[^,.;:]{1,80} (?:é|son) (?:unha?s? )?(?:tipos?|clases?|formas?|grupos?|familias?|ramas?) (?:de|con) "),
    supposes=p(r"\b(?:sup[oó]n\w*|supoñ\w+|asúm\w+|asum(?:imos|ese|indo)|a hipótese é)\b"),
    indirect=p(r"\bé se\b"),
    self_reference=p(r"\b(?:n?est[ea] (?:capítulo|sección|apartado|traballo|memoria|anexo|tf[gm])|(?:o|a|no|na) (?:capítulo|sección|anexo)"
             r"(?: seguinte| anterior|\W+$|\W+\()|a continuación(?! d)|máis adiante|imos ver)\b"),
    informs=p(r"\b(?:amos\w+|mostr\w+|demostr\w+|demóstr\w+|suxir\w+|suxír\w+|indica\w*|indíc\w+|confirm\w+|conclú\w+|conclu\w+|atop\w+"
              r"|atóp\w+|observ\w+|obsérv\w+|comprob\w+|comprób\w+|revel\w+|conseg\w+|compr\w+|vemos|vese|ver(?: tamén)?)\s+que\b"),
    step=p(r"^(?:\w*[áéíóú]\w*(?:se|nse)|\w*(?:anse|ense|inse|rase|arase))$|\bfo(?:i|ron) (?:necesario )?(?:implementad|calculad|adestrad|axustad|calcular|axustar|adestrar)"),
    happens=p(r"^(?:obsérv|ve|vén|apréci|redúc|estabilíz|mantén|mante|débe|debe|correspónd|comprób|demóstr|próba|sábe|anúl|cúmpre|perd|pérd"
              r"|convért|parec|compórt|relación|basea|basé|producí?|prodúc|acad|superpoñ|sitú|concentr|pód|fundament|caracteriz|distíng|compón|adoit|reflíct)"),
    leading_clause=p(r"^\W*(?:(?:polo tanto|ademais|por iso|en definitiva|agora|despois|logo|así), )?(?:dado que|xa que|posto que|como|se|cando|para|tendo en conta|unha vez)\b[^,;:]*,"),
    we_state=p(r"^(?:te[mñr]|sent|sab|deb|viv|som|sexam|est[ai]|h[ae]|ve[mr]|coñec|necesit|cre)"),
    quantity=p(r"\d+(?:(?:\{,\}|[.,])\d+)|\d\W{0,6}%|\d\s*veces|\b(?:metade|terzo|cuarto|dobre|triplo|maioría)\b"),
    types=(
        ("cause", p(r"\b(?:porque|xa que|debido a|por iso|polo tanto|por tanto|en consecuencia|provoca\w*|causa\w*|fai que|fan que|así que|grazas a|débese a|déb\w+ a)\b")),
        ("comparison", p(r"\b(?:máis|menos|maior(?:es)?|menor(?:es)?|mellor(?:es)?|peor(?:es)?|supera\w*|igual(?:es)?|semellante\w*|parecid\w+|coincide\w*|distint\w+)\b")),
        ("generalization", p(r"\b(?:sempre|nunca|tod[oa]s?|ningún|ningunha|calquera|nada|só|únic[oa]s?|adoita\w*|habitual\w*|case)\b")),
        ("judgement", p(r"\b(?:bo|boa|bos|boas|ben|mal|important\w+|relevante\w*|axeitad\w+|adecuad\w+|convén|cómpre|hai que|recoméndase|limitación\w*|vantaxe\w*|inconveniente\w*|útil|útiles|suficiente\w*)\b")),
    ),
    inherits=p(r"^\W*(?:e |pero |mais )?(?:por iso|polo tanto|por tanto|en consecuencia|así|logo|de aí|é dicir|isto|iso|este|esta|estes|estas|ese|esa|eses|esas"
             r"|ambos|ambas|neste caso|nese caso|con isto|con est[ea]s?|dest[ea]s? \w+|de feito|en concreto|por exemplo)\b"),
    reasons=p(r"\b(?:porque|xa que|posto que|dado que|debido a|pois)\b|^\W*como\b[^.]*,"),
)

ART_ES = r"(?:(?:el|la|los|las|un|una|unos|unas|al|del|de|como|por|le|les|a)\s+)*"
ES = Language(
    code="es",
    markers=words("una con del el los las es más también cuando y pero entre muy está son hay sin esto unas entonces sólo"),
    links=words("de del con en a al el la los las lo por para y e o u un una unos unas"),
    function_words=words("no son solo sólo ya pero es ser está están muy más menos sin sobre entre como cada se"),
    enclitics=tuple("se nse lo la los las le les".split()),
    determiners=words("el la los las un una unos unas del al este esta ese esa cada de su sus"),
    infinitive="r", articles=ART_ES,
    before=p(r"(?:llam[aáo]\w*|denomin\w+|defin[ei]\w*|conoc\w+ como|entiende por|recibe el nombre|introduc\w+|se dice)(?:se|le|les)?",
            B, "+", ART_ES, "$"),
    after=p("^", B, r"*(?:(?:es|son)\s+(?:un|una|unos|unas)\b|se (?:denomina|define|llama)n?\b|consisten? en\b|,\s*(?:esto es|es decir|o sea)\b)"),
    let_be=p(r"\b(?:sean?|denot\w+|escrib\w+|llam\w+)\b[^.;,]*$"),
    abbreviations=words("sec fig ec cap ej alg prop tab pág pp ed vol núm"),
    conjunctions=words("y e o u"),
    generic=words("""tiene tienen queda quedan deja va hace puede debe un dos tres cuatro cinco seis siete ocho nueve diez
        primero segundo tercero último único mismo otro mayor menor mejor peor propio distinto partir resto"""),
    apposition=p("^", B, r"*(?:,?\s*(?:que\s+)?(?:es|son|indica|denota|representa|mide|cuenta)", B, r"+|(?:,\s*)?(?=(?:el|la|los|las|un|una)\s))"
                r"(?:el|la|los|las|un|una|cuántos|cuántas)?", B, r"*[^\W\d_]{3,}"),
    introduces=p(r"\b(?:donde|con|siendo|y|aquí|sean?)", B, r"*$|,\s*$"),
    plural="s", adverb_suffix="mente",
    defines=p(r"\b(?:se llaman?|llamad[oa]s?|llamamos|se denominan?|denominad[oa]s?|se define\w*|definimos|recibe el nombre|dec?i(?:mos|remos) que|se dice que es|se entiende por|se conoce como"
             r"|se escribe|denota\w*)\b|^\W*(?:donde|siendo)\b|^\W*sean?\b"
             r"|^(?:[^,]{1,40}, )?una? [^,.;]{1,60} es una? "
             r"|^[^,.;:]{1,80} (?:es|son) (?:un[oa]?s? )?(?:tipos?|clases?|formas?|grupos?|familias?|ramas?) (?:de|con) "),
    supposes=p(r"\b(?:sup[oó]n\w*|supuest\w+|se asume\w*|asumimos|la hipótesis es)\b"),
    indirect=p(r"\bes si\b"),
    self_reference=p(r"\b(?:est[ea] (?:capítulo|tema|sección|apartado|trabajo|memoria|anexo|artículo|documento|informe|estudio)|(?:el|la) (?:capítulo|sección|anexo)"
             r"(?: siguiente| anterior|\W+$|\W+\()|a continuación(?! d)|más adelante|vamos a ver)\b"),
    informs=p(r"\b(?:muestr\w+|mostr\w+|demostr\w+|demuestr\w+|sugier\w+|indica\w*|confirm\w+|conclu\w+|encontr\w+|observ\w+"
              r"|comprob\w+|comprueb\w+|revel\w+|conseg\w+|vemos|ve|ver(?: también)?)\s+que\b"),
    # Only verbs for what the writer does: «se encuentra», «se caracteriza» or «se puede ver» say how something is.
    step=p(r"\bse (?:h[ae]n? |va a |van a )?(?:us|utiliz|emple|ajust|eleg|elig|escog|calcul|compar|divid|mid|med|repit|repet|entren|estim|aplic|constru|obtuv|obtendr"
           r"|estudi|analiz|present|muestr|mostr|describ|explic|consider|toma|tomó|recog|recopil|selecc|gener|simul|implement|evalú|evalu|inclu|elimin|realiz|hace una|hizo)\w*"
           r"|\bvamos a (?!ver\b)|\bhemos (?:emplead|utilizad|usad|calculad|considerad|definid|obtenid|ajustad)o\b"
           r"|^\W*(?:usamos|utilizamos|ajustamos|elegimos|calculamos|comparamos|dividimos|medimos|repetimos)\b"),
    happens=p(r"(?!)"),
    leading_clause=p(r"^\W*(?:(?:por tanto|por lo tanto|además|por eso|en definitiva|ahora|después|luego|así), )?(?:dado que|ya que|puesto que|como|si|cuando|para|teniendo en cuenta|una vez)\b[^,;:]*,"),
    we_state=p(r"^(?:ten|sent|sab|deb|viv|som|seam|est[aá]|h[ae]|ve[mr]|conoc|necesit|cre)"),
    quantity=p(r"\d+(?:(?:\{,\}|[.,])\d+)|\d\W{0,6}%|\d\s*veces|\b(?:mitad|tercio|cuarto|doble|triple|mayoría)\b"),
    types=(
        ("cause", p(r"\b(?:porque|ya que|debido a|por eso|por lo tanto|por tanto|en consecuencia|provoca\w*|causa\w*|hace que|hacen que|así que|gracias a|se deben? a)\b")),
        ("comparison", p(r"\b(?:más|menos|mayor(?:es)?|menor(?:es)?|mejor(?:es)?|peor(?:es)?|supera\w*|igual(?:es)?|semejante\w*|parecid\w+|coincide\w*|distint\w+)\b")),
        ("generalization", p(r"\b(?:siempre|nunca|tod[oa]s?|ningún|ninguna|cualquier\w*|nada|s[oó]lo|únic[oa]s?|suele\w*|habitual\w*|casi)\b")),
        ("judgement", p(r"\b(?:buen\w*|bien|mal\w?|important\w+|relevante\w*|adecuad\w+|conviene|hay que|se recomienda|limitación\w*|limitaciones|ventaja\w*|inconveniente\w*|útil|útiles|suficiente\w*)\b")),
    ),
    inherits=p(r"^\W*(?:y |pero )?(?:por eso|por lo tanto|por tanto|en consecuencia|así|luego|de ahí|es decir|esto|eso|este|esta|estos|estas|ese|esa|esos|esas"
             r"|ambos|ambas|en este caso|en ese caso|con esto|con est[ao]s?|de hecho|en concreto|por ejemplo)\b"),
    reasons=p(r"\b(?:porque|ya que|puesto que|dado que|debido a|pues)\b|^\W*como\b[^.]*,"),
)

ART_EN = r"(?:(?:the|a|an|as|by|to|be|so-called)\s+)*"
EN = Language(
    code="en",
    markers=words("the of and is to that are with this we which was were from by not it be"),
    links=words("of the a an for in on with by to and or from at"),
    function_words=words("""can will may might must does do should could would like near up down no not s t don doesn isn aren ve re ll d
        one two three four five six seven eight nine ten i well still even just while more most less least
        is are was were be been being has have had"""),
    enclitics=(), determiners=words("the a an each every its their our"),
    infinitive="", articles=ART_EN,
    before=p(r"(?:called|calls?|termed|known as|named|referred to as|refer to(?: this| it)? as|defined?|denoted? by|introduces?)", B, "+", ART_EN, "$"),
    after=p("^", B, r"*(?:(?:is|are)\s+(?:a|an|the)\b|(?:is|are) (?:called|defined|known)\b|refers? to\b|consists? of\b|,\s*(?:that is|i\.e\.)"
              r"|,\s*(?:defined|also known) as\b)"),
    let_be=p(r"\b(?:let|denote|denotes|denoted|write|call)\b[^.;,]*$"),
    abbreviations=words("sec fig eq ch eg ie alg prop tab pp ed vol no al et etc vs"),
    conjunctions=words("and or"),
    generic=words("""first second third last same other own different rest such way make made use used using see given
        larger smaller better worse best worst many much few new"""),
    apposition=p("^", B, r"*(?:,?\s*(?:is|are|denotes?|represents?|indicates?|measures?|counts?)", B, r"+|(?:,\s*)?(?=(?:the|a|an)\s))"
                r"(?:the|a|an|how)?", B, r"*[^\W\d_]{3,}"),
    introduces=p(r"\b(?:where|with|and|here|let)", B, r"*$|,\s*$"),
    plural="s", adverb_suffix="ly",
    defines=p(r"\b(?:(?:is|are|be) (?:called|termed|named|defined|denoted|known as|referred to as)|we (?:call|define|denote|write)|denotes?|refers to)\b"
             r"|^\W*where\b|^\W*let\b"
             r"|^(?:[^,]{1,40}, )?an? [^,.;]{1,60} is an? "
             r"|^[^,.;:]{1,80} (?:is|are) (?:an? )?(?:types?|kinds?|forms?|groups?|family|families|class|classes|branch|branches) of "
             r"|\b(?:primary|secondary|main) (?:outcomes?|end ?-?points?)(?: \w+)? (?:was|were|is|are|included?)\b"),
    supposes=p(r"\b(?:suppose|assum\w+|the hypothesis is)\b"),
    indirect=p(r"\b(?:is|are) whether\b"),
    self_reference=p(r"\b(?:this (?:chapter|section|paper|article|work|appendix|thesis|document|report|study)|the (?:next|previous|following) (?:chapter|section)"
             r"|the (?:\w+ )?(?:aims?|objectives?|purpose|goals?) (?:of (?:this|the|our)|was|were|is)\b"
             r"|(?:chapter|section|appendix) \w+ (?:describes|presents|introduces|discusses|gives)|in what follows|as follows)\b"
             r"|^\W*(?:(?:objectives?|aims?|purpose)\W+)?to (?:evaluate|compare|determine|assess|investigate|examine|study|explore|observe|test|identify|analy[sz]e|estimate|describe|develop|establish|characteri[sz]e)\b(?![^.]*, \w+(?: \w+)? (?:is|are|has|have)\b)"),
    informs=p(r"\b(?:show(?:s|n|ed)?|demonstrat\w+|reveal\w*|suggest\w*|indicat\w+|confirm\w*|conclud\w+|estimat\w+|find|found|observed?|report(?:s|ed)?"
              r"|prove[sdn]?|highlights?|illustrates?|provides?|establish\w*|see) (?:that|a|an|the|how)\b"),
    step=p(r"\bwe (?:then |also |both |\w+ly |first |now |will |shall |do not |did not )?(?:use|fit|choose|compute|train|split|select|measure|repeat|consider|compare|apply|run|evaluate|report|take|set|add"
           r"|begin|begun|began|obtain|emulate|study|highlight|address|prioritize|establish|discuss|describe|present|introduce|derive|construct|build|sample|simulate|estimate|focus"
           r"|obtained|studied|addressed|established|discussed|described|presented|introduced|derived|constructed|built|sampled|simulated|estimated|focused|used|fitted|chose|computed|trained|selected|measured|repeated|considered|compared|applied|ran|evaluated|reported|took|added|conducted|performed|analy[sz]ed|examined|investigated|assessed|tested|hypothesi[sz]ed|aimed?|sought|designed|enrolled|assigned|allocated|collected|developed)\b"
           r"|\bwere (?:then |also |\w+ly )?(?:assigned|allocated|enrolled)\b"
           r"|\b(?:was|were) (?:then |also |both |\w+ly )?(?:computed|fitted|chosen|used|trained|selected|measured|repeated|collected|split|applied|evaluated|obtained|simulated|modell?ed|implemented|performed|conducted|recruited|invited|randomi[sz]ed|excluded|assessed|administered|calculated|determined|divided|analy[sz]ed|examined|asked|monitored"
           r"|stratified|blinded|masked|repeated|investigated|tested|studied|adopted|undertaken|prescribed|delivered|interviewed|carried out|defined|recorded|compared|developed|classified|categori[sz]ed|taken)\b"),
    happens=p(r"(?!)"),
    leading_clause=p(r"^\W*(?:(?:therefore|moreover|furthermore|thus|then|now|finally), )?(?:since|because|as|if|when|while|to|given|after|once|for|in)\b[^,;:]*,"),
    we_state=p(r"(?!)"),
    quantity=p(r"\d+(?:[.,]\d+)|\d\W{0,6}%|\d\s*times|\b(?:half|third|quarter|twice|double|triple|majority|most of)\b"),
    types=(
        ("cause", p(r"\b(?:because|since|due to|therefore|thus|hence|consequently|causes?|caused|leads? to|makes? it|so that|thanks to|as a result)\b")),
        ("comparison", p(r"\b(?:more|less|fewer|greater|smaller|larger|higher|lower|better|worse|best|worst|outperforms?|exceeds?|equal|similar|than|different)\b")),
        ("generalization", p(r"\b(?:always|never|all|every|none|any|nothing|only|unique|usually|typically|generally|almost|no)\b")),
        ("judgement", p(r"\b(?:good|(?<!as )well|bad|important|relevant|suitable|appropriate|should|recommended|limitations?|advantages?|drawbacks?|useful|sufficient|crucial|significant)\b")),
    ),
    inherits=p(r"^\W*(?:and |but )?(?:therefore|thus|hence|consequently|so|then|that is|this|these|those|such|both|in this case|in that case|with this|in fact|for example|as a result|it)\b"),
    reasons=p(r"\b(?:because|since|given that|due to)\b|^\W*as\b[^.]*,"),
    thousands=",",
)
LANGUAGES = {x.code: x for x in (GL, ES, EN)}


def detect_language(text: str) -> str | None:
    """The language with the most common words of its own. If there is no clear winner, none: the person has to say it."""
    c = Counter(re.findall(r"[^\W\d_]+", text.lower()))
    v = sorted(((sum(c[w] for w in x.markers), k) for k, x in LANGUAGES.items()), reverse=True)
    return v[0][1] if v[0][0] >= 3 and v[0][0] >= 1.3 * v[1][0] else None
