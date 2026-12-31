"""Einkaufslisten: Menge aus dem Text lesen und die Abteilung im Laden vorschlagen.

Vorrang hat, was die Person selbst eingestellt oder schon gekauft hat (Tabelle shop_known), erst danach die Wortliste.
"""
import re

from . import db

WORDS = {
    "obst": "obst gemüse salat apfel äpfel birne birnen banane bananen orange orangen mandarinen zitrone zitronen limetten trauben "
            "erdbeeren himbeeren blaubeeren heidelbeeren kirschen pflaumen pfirsiche nektarinen melone ananas kiwi mango avocado beeren "
            "tomate tomaten gurke gurken paprika zucchini aubergine kartoffel kartoffeln karotten möhren zwiebel zwiebeln knoblauch lauch "
            "sellerie brokkoli blumenkohl kohl kohlrabi spinat radieschen rettich spargel kürbis champignons pilze ingwer petersilie "
            "schnittlauch basilikum kräuter rucola feldsalat mais",
    "brot": "brot brötchen semmel semmeln brezel brezeln brezen toast toastbrot baguette croissant kuchen hefezopf wecken wraps",
    "kuehl": "milch butter margarine käse quark joghurt jogurt sahne schmand frischkäse mozzarella feta parmesan ei eier skyr kefir "
             "pudding tofu hefe pizzateig blätterteig",
    "fleisch": "fleisch hackfleisch wurst schinken salami speck hähnchen hühnchen pute putenbrust rind schwein schnitzel steak braten "
               "gulasch bratwurst würstchen maultaschen leberkäse lyoner fisch lachs forelle garnelen",
    "tk": "tiefkühlpizza fischstäbchen eis eiswürfel pommes",
    "vorrat": "nudeln spaghetti pasta reis mehl zucker salz pfeffer gewürz gewürze öl olivenöl essig senf ketchup mayonnaise soße sauce "
              "tomatenmark passata linsen bohnen kichererbsen erbsen brühe suppe konserven dosentomaten thunfisch müsli haferflocken "
              "cornflakes marmelade honig nutella erdnussbutter backpulver vanillezucker puderzucker paniermehl kokosmilch grieß couscous "
              "kaffee kaffeebohnen kakao tee knödel spätzle rosinen",
    "suess": "schokolade kekse keks chips gummibärchen bonbons kaugummi nüsse erdnüsse salzstangen cracker pralinen riegel popcorn süßigkeiten",
    "getraenke": "wasser mineralwasser sprudel saft apfelsaft orangensaft cola limo limonade fanta spezi bier radler wein sekt eistee "
                 "sirup getränke hafermilch",
    "drogerie": "shampoo duschgel seife zahnpasta zahnbürste zahnbürsten zahnseide deo creme sonnencreme rasierer rasierklingen "
                "taschentücher wattestäbchen windeln feuchttücher pflaster tampons binden haarspray",
    "haushalt": "klopapier toilettenpapier küchenrolle küchenpapier spülmittel spültabs spülmaschinentabs waschmittel weichspüler "
                "putzmittel reiniger entkalker müllbeutel müllsäcke alufolie frischhaltefolie backpapier schwämme schwamm batterien "
                "kerzen servietten gefrierbeutel glühbirne",
    "tier": "katzenfutter hundefutter katzenstreu streu vogelfutter futter leckerli",
}
AREAS = (*WORDS, "sonst")
LOOKUP = {word: area for area, words in WORDS.items() for word in words.split()}
UNITS = ("x|×|g|gr|gramm|kg|kilo|ml|cl|l|liter|stk|stück|pack|packung|packungen|pck|dose|dosen|flasche|flaschen|bund|becher|glas|gläser|"
         "kiste|kisten|kasten|kästen|beutel|tüte|tüten|netz|rolle|rollen|tafel|tafeln|scheiben|cans?|bottles?|packs?")
AMOUNT = re.compile(rf"(\d+(?:[.,/]\d+)?\s*(?:(?:{UNITS})\b\.?|×)?)\s+(\S.*)", re.I | re.S)


def fold(text):
    return " ".join(text.casefold().split())


def split(text):
    """„2 l Milch“ → („2 l“, „Milch“)"""
    m = AMOUNT.fullmatch(text.strip())
    return (m[1].strip()[:40], m[2].strip()) if m else ("", text.strip())


def pieces(text):
    """Mehrere Artikel auf einmal, getrennt durch Komma oder Zeile. Das Komma in „1,5 l“ trennt nicht."""
    return [p.strip() for p in re.split(r"\n|,(?!\d)", text) if p.strip()]


def by_words(text):
    words = re.findall(r"\w+", fold(text))
    if any(w == "tk" or w.startswith(("tiefkühl", "gefroren")) for w in words):
        return "tk"
    # Bei zusammengesetzten Wörtern zählt das Ende: Apfelsaft ist Saft. Kurze Wörter müssen ganz passen
    for fits in (str.__eq__, str.endswith, str.startswith):
        hits = [k for k in LOOKUP for w in words if fits(w, k) and (len(k) > 3 or w == k)]
        if hits:
            return LOOKUP[max(hits, key=len)]
    return "sonst"


def guess(user_id, text):
    known = db.one("SELECT area FROM shop_known WHERE user_id=? AND key=?", user_id, fold(text))
    return known["area"] if known else by_words(text)


def learn(user_id, item, bought=0):
    if item["text"].strip():
        db.run("INSERT INTO shop_known(user_id,key,name,area,used) VALUES(?,?,?,?,?) ON CONFLICT(user_id,key) DO UPDATE SET "
               "name=excluded.name,area=excluded.area,used=used+excluded.used",
               user_id, fold(item["text"])[:200], item["text"][:200], item["area"], bought)
