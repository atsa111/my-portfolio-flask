import hashlib
import random

VERDICTS = [
    ("proved",   "✅ Доказано"),
    ("refuted",  "❌ Опровергнуто"),
    ("godel",    "⚠️ Неразрешимо (теорема Гёделя)"),
]

PROOF_TEMPLATES = [
    "Предположим противное: «{S}» ложно. Тогда по лемме Цорна существует максимальный элемент в множестве контрпримеров. Но этот элемент не может быть максимальным по определению. Противоречие. ∎",
    "Рассмотрим булеву алгебру высказываний над полем характеристики 2. Утверждение «{S}» сводится к тождеству 1=1 после приведения по модулю 2. Следовательно, тавтология. ∎",
    "По индукции. База: для n=1 утверждение «{S}» очевидно. Шаг: если верно для n, то верно и для n+1 в силу монотонности функтора. Значит, верно для всех n. ∎",
    "Воспользуемся теоремой о неподвижной точке. Отображение f(x) = «{S}» непрерывно в полной решётке. По теореме Клини существует наименьшая неподвижная точка, и она равна истине. ∎",
    "Сведём задачу к проблеме остановки. Если «{S}» ложно, то машина Тьюринга, проверяющая это, зацикливается. Но она не зацикливается (проверено эмпирически). Значит, «{S}» истинно. ∎",
]

GODEL_TEMPLATES = [
    "Утверждение «{S}» эквивалентно утверждению о собственной недоказуемости в данной формальной системе. По первой теореме Гёделя о неполноте оно не может быть ни доказано, ни опровергнуто средствами системы. ∎",
    "Рассмотрим формулу G ⇔ «{S}» ∧ ¬Provable(⌜G⌝). Она истинна, но недоказуема. Следовательно, вопрос о «{S}» лежит вне аксиоматики. ∎",
]

REFUTED_TEMPLATES = [
    "Контрпример: возьмём ε = 0. Тогда «{S}» нарушается уже на первом шаге индукции. Опровергнуто. ∎",
    "По теореме о среднем значении существует точка, где производная утверждения «{S}» отрицательна. Значит, утверждение убывает и в пределе ложно. ∎",
    "Рассмотрим контрпример из задачи 13 ЕГЭ. Он прямо противоречит «{S}». Опровергнуто. ∎",
]

CHECK_LINES = [
    "checking lemma...",
    "applying modus ponens...",
    "unifying free variables...",
    "resolving contradiction...",
    "normalizing proof term...",
    "consulting Z3 solver...",
    "running Coq tactic auto...",
    "searching for counterexample...",
]

def verdict_for(user_id: str, statement: str):
    key = f"{user_id}::{statement.strip().lower()}".encode("utf-8")
    digest = hashlib.sha256(key).hexdigest()
    idx = int(digest[:8], 16) % len(VERDICTS)
    code, label = VERDICTS[idx]
    return code, label, digest

def make_proof(code: str, statement: str, digest: str):
    rng = random.Random(digest)
    if code == "proved":
        tpl = rng.choice(PROOF_TEMPLATES)
    elif code == "refuted":
        tpl = rng.choice(REFUTED_TEMPLATES)
    else:
        tpl = rng.choice(GODEL_TEMPLATES)
    return tpl.format(S=statement.strip())

def check_lines(digest: str, n=6):
    rng = random.Random(digest + "lines")
    return rng.sample(CHECK_LINES, min(n, len(CHECK_LINES)))
