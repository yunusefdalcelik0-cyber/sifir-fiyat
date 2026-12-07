"""Model adından segment (A-F) bulur.

Kurallar F'den A'ya doğru sırayla denenir, ilk eşleşen kazanır.
Eşleşmeyen modeller data/unmapped.json dosyasına yazılır; oraya düşen
modelleri aşağıdaki listelerden uygun segmente ekleyebilirsiniz.
Segment kabulü: SUV'lar kendi boyut sınıfına göre sayılır (örn. B-SUV -> B).
"""
import re

_RULES = [
    ("F", [
        r"7 serisi", r"8 serisi", r"\bi7\b", r"\bs[- ]?serisi\b", r"\bs[- ]?class\b", r"\beqs\b",
        r"\ba8\b", r"model s\b", r"model x\b", r"\bpanamera\b", r"\btaycan\b", r"\bcullinan\b",
    ]),
    ("E", [
        r"5 serisi", r"\bi5\b", r"\bx5\b", r"\bx6\b", r"\bix\b(?!\d)", r"\be[- ]?serisi\b", r"\be[- ]?class\b",
        r"\bgle\b", r"\beqe\b", r"\ba6\b", r"\bq7\b", r"\bq8\b", r"\bs90\b", r"\bxc90\b", r"\bev9\b",
        r"\btouareg\b", r"land cruiser", r"\brx\b", r"grand cherokee", r"\bhan\b", r"\btang\b",
    ]),
    ("D", [
        r"3 serisi", r"4 serisi", r"\bi4\b", r"\bx3\b", r"\bix3\b", r"\bc[- ]?serisi\b", r"\bc[- ]?class\b", r"\bglc\b",
        r"\ba4\b", r"\ba5\b", r"\bq5\b", r"\bs60\b", r"\bv60\b", r"\bxc60\b", r"\bpassat\b", r"\barteon\b",
        r"\bid\.?7\b", r"\bsuperb\b", r"\bkodiaq\b", r"\binsignia\b", r"\b508\b", r"\b5008\b", r"\bc5 x\b",
        r"\bmustang\b", r"\bexplorer\b", r"\bcr-v\b", r"\bsportage hev\b", r"\bsorento\b", r"\bev6\b",
        r"\bsanta fe\b", r"\bioniq ?[56]\b", r"\brav4\b", r"\bcamry\b", r"\bbz4x\b", r"\bx-trail\b", r"\bariya\b",
        r"\bcx-5\b", r"\bcx-60\b", r"mazda ?6", r"\btarraco\b", r"\btavascan\b", r"\bnx\b", r"model [3y]\b",
        r"\bt10f\b", r"\bseal\b", r"\bsealion\b", r"\btiggo 8\b", r"\brafale\b", r"\bespace\b", r"\btalisman\b",
        r"\bwrangler\b", r"\benyaq\b", r"\bgrandland x\b",
    ]),
    ("C", [
        r"1 serisi", r"2 serisi", r"\bx1\b", r"\bix1\b", r"\bix2\b", r"\bx2\b", r"\ba[- ]?serisi\b", r"\ba[- ]?class\b",
        r"\bcla\b", r"\bgla\b", r"\bglb\b", r"\beqa\b", r"\beqb\b", r"\ba3\b", r"\bq3\b", r"\bq4\b", r"\bxc40\b", r"\bec40\b", r"\bex40\b",
        r"\bux\b", r"\bgolf\b", r"\bid\.?[34]\b", r"\bid\.?5\b", r"\btiguan\b", r"\boctavia\b", r"\bkaroq\b", r"\belroq\b",
        r"\bastra\b", r"\bgrandland\b", r"\b308\b", r"\b3008\b", r"\b408\b", r"\bc4\b", r"\bc4 x\b", r"\bc5 aircross\b",
        r"\bfocus\b", r"\bkuga\b", r"\bcivic\b", r"\bhr-v\b", r"\bzr-v\b", r"\bceed\b", r"\bxceed\b", r"\bsportage\b",
        r"\bniro\b", r"\bev3\b", r"\bi30\b", r"\belantra\b", r"\btucson\b", r"\bcorolla\b", r"\bc-hr\b", r"\bleon\b",
        r"\bateca\b", r"\bformentor\b", r"\bborn\b", r"\bqashqai\b", r"\bleaf\b", r"mazda ?3", r"\bcx-30\b", r"\bs-cross\b",
        r"\bcountryman\b", r"\bcompass\b", r"\bmegane\b", r"\bmégane\b", r"\baustral\b", r"\bkadjar\b", r"\barkana\b", r"\bscenic\b",
        r"\bscénic\b", r"\bboreal\b", r"\bduster\b", r"\bbigster\b", r"\begea\b", r"\btipo\b", r"\blinea\b", r"\bt10x\b",
        r"\bmg ?4\b", r"\bmg ?hs\b", r"\bhs\b", r"\batto ?3\b", r"\bdolphin\b", r"\btiggo 7\b", r"\bomoda\b", r"\bscala\b",
        r"\bdacia ?bigster\b", r"\bid\. ?buzz\b", r"\bvitara\b(?! b)",
    ]),
    ("B", [
        r"\bclio\b", r"\bcaptur\b", r"\bsymbioz\b", r"\btaliant\b", r"\brenault ?5\b", r"\br5\b", r"\bsandero\b", r"\blogan\b",
        r"\bjogger\b", r"\bgrande panda\b", r"\bpanda\b", r"\b600\b", r"\bi20\b", r"\bbayon\b", r"\binster\b", r"\bkona\b",
        r"\byaris\b", r"\bpolo\b", r"\bt-cross\b", r"\bt-roc\b", r"\btaigo\b", r"\bfabia\b", r"\bkamiq\b", r"\bcorsa\b",
        r"\bmokka\b", r"\bfrontera\b", r"\b208\b", r"\be-?208\b", r"\b2008\b", r"\be-?2008\b", r"\bc3\b", r"\bc3 aircross\b", r"\be-?c3\b",
        r"\bfiesta\b", r"\bpuma\b", r"\bjazz\b", r"\brio\b", r"\bstonic\b", r"\bibiza\b", r"\barona\b", r"\bmicra\b", r"\bjuke\b",
        r"mazda ?2", r"\bswift\b", r"\bcooper\b", r"\bavenger\b", r"\brenegade\b", r"\bzs\b", r"\bmg ?3\b", r"\batto ?2\b",
        r"\btiggo 4\b", r"\bec3\b", r"\be vitara\b", r"\bex30\b", r"\btogo\b", r"\bpulse\b",
    ]),
    ("A", [
        r"\b500e?\b", r"\bami\b", r"\baygo\b", r"\bpicanto\b", r"\bi10\b", r"\bspring\b", r"\btwingo\b",
        r"\b108\b", r"\bc1\b", r"\bup!?\b", r"\bcitigo\b", r"\bmii\b", r"\btopolino\b",
    ]),
]

_COMPILED = [(seg, re.compile("|".join(pats), re.I)) for seg, pats in _RULES]


def segment_for(brand: str, model: str, version: str = "") -> str | None:
    text = f"{model} {version}".lower()
    # önce sadece model adına bak (versiyon metni yanlış eşleşme yaratmasın)
    for src in (model.lower(), text):
        for seg, rx in _COMPILED:
            if rx.search(src):
                return seg
    return None
