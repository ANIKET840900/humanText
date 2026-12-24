"""Lexicon for the local humanizer. Conservative, meaning-preserving swaps only."""

PROTECTED_TERMS = {
    "api", "apis", "http", "https", "url", "urls", "json", "xml", "sql",
    "cpu", "gpu", "ram", "ssd", "python", "javascript", "typescript", "react",
    "fastapi", "pytorch", "roberta", "bert", "deberta", "llm", "llms", "nlp",
    "tf-idf", "cosine", "wikipedia", "copyleaks", "turnitin", "gptzero", "zerogpt",
}

AI_MARKERS = [
    "moreover", "furthermore", "additionally", "in conclusion", "in summary",
    "it is important to note", "it is worth noting", "this means that",
    "a wide range of", "plays a crucial role", "plays a vital role",
    "in today's world", "rapidly evolving", "ever-evolving",
    "delve", "tapestry", "landscape", "realm", "pivotal", "crucial", "multifaceted",
    "robust", "seamless", "innovative", "groundbreaking", "cutting-edge",
    "comprehensive", "intricate", "endeavor", "utilize", "facilitate",
    "notably", "consequently", "nevertheless",
]

WORD_REPLACEMENTS = {
    "utilize": "use", "utilizes": "uses", "utilized": "used",
    "leverage": "use", "leverages": "uses", "leveraged": "used",
    "commence": "start", "commenced": "started",
    "demonstrate": "show", "demonstrates": "shows", "demonstrated": "showed",
    "facilitate": "support", "facilitates": "supports", "facilitated": "supported",
    "approximately": "about", "numerous": "many", "various": "several",
    "significant": "clear", "ensure": "make sure", "assists": "helps",
    "assist": "help", "provides": "gives", "obtain": "get", "enables": "lets",
    "fundamental": "basic", "essential": "needed", "crucial": "important",
    "additionally": "also", "furthermore": "also", "moreover": "also",
    "consequently": "so", "subsequently": "later", "therefore": "so",
    "thus": "so", "hence": "so",
    "implement": "carry out", "implemented": "carried out",
    "methodology": "method", "optimal": "best", "initiate": "start",
    "prioritize": "rank first", "sufficient": "enough",
    "in order to": "to", "due to the fact that": "because",
    "a large number of": "many", "at this point in time": "now",
    "is able to": "can", "has the ability to": "can",
    "with regard to": "about", "with respect to": "about",
    "in the event that": "if", "for the purpose of": "to",
    "make use of": "use", "take into consideration": "consider",
    "it is important to note that": "",
    "it should be noted that": "",
    "it is worth noting that": "",
}

REGISTER_SWAPS = {
    "academic": {
        "show": "demonstrate", "shows": "demonstrates",
        "get": "obtain", "gets": "obtains",
        "find out": "determine", "big": "substantial",
        "a lot of": "a considerable amount of",
        "help": "support", "helps": "supports",
        "need": "require", "needs": "requires",
        "end": "conclude", "ends": "concludes",
        "use": "employ", "uses": "employs",
    },
    "conversational": {
        "demonstrate": "show", "demonstrates": "shows",
        "utilize": "use", "utilizes": "uses",
        "commence": "start", "commences": "starts",
        "approximately": "about", "numerous": "many",
        "additional": "extra", "subsequently": "later",
        "concerning": "about", "regarding": "about",
        "endeavor": "effort", "obtain": "get", "obtains": "gets",
        "purchase": "buy", "purchased": "bought",
        "require": "need", "requires": "needs",
    },
    "professional": {
        "get": "obtain", "gets": "obtains",
        "a lot of": "a significant amount of",
        "show": "demonstrate", "shows": "demonstrates",
        "buy": "purchase", "start": "begin",
        "end": "conclude", "need": "require",
        "big": "substantial", "help": "support",
    },
}

TRANSITION_ALTERNATIVES = {
    "however": ["Still", "Even so", "That said", "But"],
    "moreover": ["On top of that", "Also", "What's more"],
    "furthermore": ["Also", "On top of that", "Beyond that"],
    "additionally": ["Also", "On top of that", "Another point:"],
    "therefore": ["So", "Because of that", "As a result"],
    "consequently": ["So", "As a result", "Because of that"],
    "in conclusion": ["To sum up", "All in all", "So"],
    "for example": ["For instance", "One example:", "Say,"],
    "in addition": ["Also", "On top of that", "What's more"],
    "nevertheless": ["Even so", "Still", "That said"],
    "thus": ["So", "That way", "As a result"],
    "overall": ["All told", "Taken together", "On the whole"],
}

EXPANSIONS = {
    "don't": "do not", "doesn't": "does not", "can't": "cannot",
    "won't": "will not", "isn't": "is not", "aren't": "are not",
    "wasn't": "was not", "weren't": "were not", "shouldn't": "should not",
    "couldn't": "could not", "wouldn't": "would not", "it's": "it is",
    "that's": "that is", "there's": "there is", "they're": "they are",
    "we're": "we are", "I'm": "I am", "I've": "I have",
}

CONTRACTIONS = {
    "do not": "don't", "does not": "doesn't", "cannot": "can't",
    "will not": "won't", "it is": "it's", "that is": "that's",
    "there is": "there's", "they are": "they're", "we are": "we're",
    "is not": "isn't", "are not": "aren't", "was not": "wasn't",
    "were not": "weren't", "should not": "shouldn't",
    "could not": "couldn't", "would not": "wouldn't",
}

SYNONYMS = {
    "important": ["central", "key", "major"],
    "significant": ["clear", "real", "notable"],
    "effective": ["useful", "practical", "workable"],
    "complex": ["complicated", "layered", "messy"],
    "improve": ["strengthen", "sharpen", "lift"],
    "provide": ["give", "offer", "supply"],
    "create": ["build", "make", "produce"],
    "increase": ["raise", "lift", "grow"],
    "reduce": ["cut", "lower", "ease"],
    "develop": ["build", "shape", "grow"],
}

REDUNDANT_MAP = {
    "in order to": "to",
    "due to the fact that": "because",
    "a large number of": "many",
    "at this point in time": "now",
    "for the purpose of": "to",
    "in the event that": "if",
    "with regard to": "about",
    "with respect to": "about",
    "is able to": "can",
    "has the ability to": "can",
    "make use of": "use",
    "take into consideration": "consider",
    "each and every": "every",
    "first and foremost": "first",
    "end result": "result",
    "future plans": "plans",
    "past history": "history",
    "basic fundamentals": "fundamentals",
    "completely eliminate": "eliminate",
}

PLAIN_MAP = {
    "utilize": "use", "utilizes": "uses", "utilized": "used",
    "commence": "start", "facilitate": "support", "facilitates": "supports",
    "facilitated": "supported", "facilitating": "supporting",
    "implement": "carry out", "subsequently": "later",
    "approximately": "about", "numerous": "many", "sufficient": "enough",
    "demonstrate": "show", "demonstrates": "shows",
    "individuals": "people", "additional": "more",
    "methodology": "method", "optimal": "best",
    "endeavor": "effort", "assistance": "help",
    "modification": "change", "modifications": "changes",
}

FORMAL_MAP = {
    "get": "obtain", "gets": "obtains", "got": "obtained",
    "show": "demonstrate", "shows": "demonstrates",
    "big": "substantial", "a lot of": "a considerable amount of",
    "help": "assist", "helps": "assists",
    "start": "begin", "starts": "begins",
    "end": "conclude", "ends": "concludes",
    "need": "require", "needs": "requires",
}

VOICE_MAP = {
    "utilize": "use", "utilizes": "uses", "utilized": "used", "utilizing": "using",
    "commence": "start", "commences": "starts", "commenced": "started",
    "terminate": "end", "terminates": "ends", "terminated": "ended",
    "facilitate": "support", "facilitates": "supports", "facilitated": "supported", "facilitating": "supporting",
    "demonstrate": "show", "demonstrates": "shows",
    "approximately": "about", "numerous": "many", "individuals": "people",
    "additional": "extra", "subsequently": "later", "concerning": "about",
    "regarding": "about", "endeavor": "effort", "obtain": "get", "obtains": "gets",
    "purchase": "buy", "purchased": "bought", "require": "need", "requires": "needs",
    "assistance": "help", "modification": "change", "modifications": "changes",
    "sufficient": "enough", "implement": "carry out", "implemented": "carried out",
    "prioritize": "rank first", "optimal": "best",
    "myriad": "many", "plethora": "excess",
    "leverage": "use", "leverages": "uses", "leveraged": "used", "leveraging": "using",
    "landscape": "field", "landscapes": "fields",
    "rapidly": "quickly", "evolving": "changing",
    "enhance": "improve", "enhances": "improves", "enhancing": "improving", "enhanced": "improved",
    "advancements": "advances", "advancement": "advance",
}

AI_CLICHE_MAP = {
    "in today's fast-paced world": "today",
    "in today's digital age": "today",
    "in the ever-evolving landscape of": "in",
    "in the ever-evolving landscape": "today",
    "in today's rapidly evolving landscape": "today",
    "it is important to note that": "",
    "it's important to note that": "",
    "it is important to mention that": "",
    "it's important to mention that": "",
    "it is worth noting that": "",
    "it's worth noting that": "",
    "it should be noted that": "",
    "needless to say, ": "",
    "plays a crucial role in": "matters for",
    "plays a vital role in": "matters for",
    "plays a significant role in": "shapes",
    "a testament to": "evidence of",
    "in the realm of": "in",
    "navigate the complexities of": "work through",
    "shed light on": "clarify",
    "pave the way for": "enable",
    "at the end of the day": "in the end",
    "when it comes to": "for",
    "a wide range of": "many",
    "a variety of": "many",
    "due to the fact that": "because",
    "in order to": "to",
    "for the purpose of": "to",
    "has the ability to": "can",
    "is able to": "can",
    "make informed decisions": "decide well",
    "data-driven decision-making": "decisions based on data",
    "data-driven decisions": "decisions based on data",
}

NOMINALIZATION_MAP = {
    "make a decision": "decide",
    "make an improvement": "improve",
    "conduct an analysis": "analyze",
    "perform an evaluation": "evaluate",
    "provide assistance": "help",
    "give consideration to": "consider",
    "have a discussion": "discuss",
    "reach a conclusion": "conclude",
    "take into account": "consider",
}


# --- feature/detector lexicons (restored) ---
COMMON_WORDS = {
    "about","after","again","also","another","any","because","before","being","between","both","but","could",
    "did","does","doing","down","each","even","every","from","give","good","great","have","here","into","just",
    "know","like","made","make","many","more","most","much","need","never","only","other","over","people","place",
    "same","should","some","still","such","take","than","that","their","them","then","there","these","they","thing",
    "think","this","those","through","time","under","very","want","well","were","what","when","where","which","while",
    "with","work","would","year","years","your","about","after","could","first","make","also","new","way","day",
    "use","used","using","get","got","said","say","says","one","two","three","four","five","can","may","might","must",
    "will","shall","not","all","out","up","our","its","who","how","why","now","him","her","she","he","you","we","they",
    "them","us","me","my","our","your","his","her","their","been","had","has","was","are","is","am","do","did","done",
}

AI_FAVORED_WORDS = {
    "delve","tapestry","landscape","realm","pivotal","crucial","multifaceted","robust","seamless","innovative",
    "groundbreaking","cutting-edge","comprehensive","intricate","leverage","utilize","facilitate","foster","underscore",
    "holistic","synergy","paradigm","transformative","notably","furthermore","moreover","additionally","consequently",
    "nevertheless","harness","navigate","elevate","optimize","streamline","empower","actionable","insights","ecosystem",
}

AI_TRANSITIONS = [
    "moreover","furthermore","additionally","in addition","consequently","nevertheless","nonetheless",
    "on the other hand","in conclusion","to summarize","overall","it is important to note","it is worth noting",
    "as a result","therefore","thus","hence","for instance","for example",
]

TRANSITION_SET = {
    "however","moreover","furthermore","additionally","consequently","nevertheless","nonetheless","therefore",
    "thus","hence","meanwhile","overall","finally","first","second","third","next","then","also",
}

HUMAN_MARKERS = [
    "i think","i feel","in my experience","to be honest","honestly","frankly","i'm not sure","not sure",
    "kind of","kinda","sort of","a bit","maybe","probably","actually","you know","i guess","we found",
    "in our case","for me","my team",
]

FIRST_PERSON = {"i","me","my","mine","myself","we","us","our","ours","ourselves"}
SECOND_PERSON = {"you","your","yours","yourself","yourselves"}

IRREGULAR_VERBS = {
    "getted": "got", "goed": "went", "runned": "ran", "eated": "ate", "buyed": "bought",
    "thinked": "thought", "comed": "came", "doed": "did", "maked": "made", "seed": "saw",
}

MISSPELLINGS = {
    "teh": "the", "recieve": "receive", "definately": "definitely", "seperate": "separate",
    "occured": "occurred", "enviroment": "environment", "wich": "which", "thier": "their",
    "adress": "address", "untill": "until",
}
