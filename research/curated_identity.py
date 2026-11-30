"""Curated identities for ingredients the automatic resolver cannot place (bridge step 1b).

Curated by annotator A (Claude) from standard Ayurvedic usage; pending human verification.
Three tables, keyed by the KG ingredient surface (variants share an entry via SAME_AS):
  PLANTS      imported drugs and spices whose Sinhala trade names are absent from Sri
              Lankan flora lists (karābu = clove ...). Only unambiguous identities;
              doubtful ones (ගොකටු, නෙරංචි, කෙළිඳ, බැබිල ...) are deliberately left out.
  SUBSTANCES  non-plant materia medica (honey, ghee, salts, metals, minerals) -> an English
              label looked up live on Wikidata (QID, ChEBI); never typed from memory.
  MIXTURES    named groups -> constituent ingredient surfaces (resolved recursively).
"""
from __future__ import annotations

PLANTS = {
    "දේවදාර": "Cedrus deodara", "අසමෝදගම්": "Trachyspermum ammi", "අසමෝද": "Trachyspermum ammi",
    "කළුදුරු": "Nigella sativa", "කරාබු": "Syzygium aromaticum", "සුදුදුරු": "Cuminum cyminum",
    "එන්සාල්": "Elettaria cardamomum", "හීන් එන්සාල්": "Elettaria cardamomum",
    "වසාවාසි": "Myristica fragrans", "ශතපුෂ්ප": "Anethum graveolens", "තේජපත්‍ර": "Cinnamomum tamala",
    "මුද්දරප්පලම්": "Vitis vinifera", "මිදි": "Vitis vinifera", "ගජතිප්පිලි": "Scindapsus officinalis",
    "අරත්ත": "Alpinia galanga", "ජටාමාංස": "Nardostachys jatamansi", "එරඬු": "Ricinus communis",
    "එරඬුතෙල්": "Ricinus communis", "අතිවිඩයම්": "Aconitum heterophyllum", "අතිවිඩයන්": "Aconitum heterophyllum",
    "කර්කටකශෘංගි": "Pistacia chinensis", "අගිල්": "Aquilaria agallocha", "ගූගුල්": "Commiphora wightii",
    "ප්‍රියංගු": "Callicarpa macrophylla", "කඵල": "Myrica esculenta", "හපුෂා": "Juniperus communis",
    "තාලිසපත්‍ර": "Abies spectabilis", "වියලිකහ": "Curcuma longa", "අමුකහ": "Curcuma longa",
    "වියලිඉඟුරු": "Zingiber officinale", "අමු ඉඟුරු": "Zingiber officinale", "පුස්කර": "Inula racemosa",
    "වච්චනාවි": "Aconitum ferox", "රත්නෙටොල්": "Plumbago indica", "රත්නෙටුල්": "Plumbago indica",
    "රසකිද": "Tinospora cordifolia", "උක්හකුරු": "Saccharum officinarum", "දෙහි ඇඹුල්": "Citrus aurantiifolia",
    "දෙහි ඇඹුලෙන්": "Citrus aurantiifolia", "ඇඹුල් දොඩම්": "Citrus aurantium", "කොරාසානි": "Hyoscyamus niger",
    "කළු ඉරමුසු": "Ichnocarpus frutescens", "සුදු ඉරමුසු": "Hemidesmus indicus", "මාසක්කා": "Quercus infectoria",
    "මදුරුතලා": "Ocimum tenuiflorum", "නාමල්": "Mesua ferrea", "නාමල්දෙණු": "Mesua ferrea",
    "බෙලිගැට": "Aegle marmelos", "වෙනිවැල්කැට": "Coscinium fenestratum", "කොට්ටම්": "Saussurea costus",
    "අබිං": "Papaver somniferum", "අබින්": "Papaver somniferum", "තලතෙල්": "Sesamum indicum",
    "පොල්තෙල්": "Cocos nucifera", "තැඹිලි වතුර": "Cocos nucifera",
}

# surface -> (English label for the Wikidata lookup, kind)
SUBSTANCES = {
    "මී පැණි": ("honey", "animal product"), "ගිතෙල්": ("ghee", "animal product"), "ගිතෙලින්": ("ghee", "animal product"),
    "එළඟිතෙල්": ("ghee", "animal product"), "ජලය": ("water", "water"), "වතුර": ("water", "water"), "දිය": ("water", "water"),
    "සීනි": ("sugar", "sugar"), "ශර්කරා": ("sugar", "sugar"), "එලකිරී": ("cow's milk", "animal product"),
    "කිරි": ("milk", "animal product"), "එළුකිරි": ("goat milk", "animal product"), "තනකිරි": ("breast milk", "animal product"),
    "කස්තුරි": ("musk", "animal product"), "මුක්තා": ("pearl", "animal product"),
    "ගන්ධක": ("sulfur", "mineral"), "ලෞහ": ("iron", "metal"), "රසදිය": ("mercury", "metal"), "පාරද": ("mercury", "metal"),
    "තාම්ර": ("copper", "metal"), "රජත": ("silver", "metal"), "ස්වර්ණ": ("gold", "metal"), "වංග": ("tin", "metal"),
    "අභ්ර": ("mica", "mineral"), "අභ්රක": ("mica", "mineral"), "මනෝසීල": ("realgar", "mineral"),
    "හරිතාල": ("orpiment", "mineral"), "හිරියල්": ("orpiment", "mineral"), "ශිලාජතු": ("shilajit", "mineral"),
    "රසසින්දූර": ("cinnabar", "mineral"), "සාදිලිංගම්": ("cinnabar", "mineral"), "ස්වර්ණමාක්ෂික": ("chalcopyrite", "mineral"),
    "ටංකණ": ("borax", "mineral"), "සවිඳලුණු": ("halite", "salt"), "සහිඳලුණු": ("halite", "salt"),
    "සුවසලුණු": ("black salt", "salt"), "යවක්ෂාර": ("potassium carbonate", "salt"), "සීනක්කාරම්": ("alum", "salt"),
    "කපුරු": ("camphor", "plant product"), "සුරා": ("alcoholic beverage", "fermented"),
}
SAME_AS = {"රසදිය ගන්ධක": ["රසදිය", "ගන්ධක"], "රස ගන්ධක": ["රසදිය", "ගන්ධක"]}   # kajjali: mercury + sulphur

MIXTURES = {
    "තිපල්": ["අරළු", "බුළු", "නෙල්ලි"], "ත්‍රිඵලා": ["අරළු", "බුළු", "නෙල්ලි"],
    "ත්‍රිකටු": ["ඉඟුරු", "ගම්මිරිස්", "තිප්පිලි"], "තිකුළු": ["ඉඟුරු", "ගම්මිරිස්", "තිප්පිලි"],
    "දශමූල": ["බෙලි", "තොටිල", "ඇත්දෙමට", "පලොල්", "වැටහිරිය", "කටුවැල්බටු", "එළබටු", "සාලපර්ණී", "පෘශ්නිපර්ණී", "ගොකටු"],
}
