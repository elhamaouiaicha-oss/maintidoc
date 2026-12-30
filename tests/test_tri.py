import json
import unittest
from unittest.mock import patch

from maintidoc import tri
from finetuning.schema import CATEGORIES, PRIORITES, messages, parse


class TestTri(unittest.TestCase):
    def test_corpus(self):
        seen = set()
        for split in ("train", "val"):
            path = tri.ADAPTER.parent / "data" / f"{split}.jsonl"
            labels, priorities = set(), set()
            for line in path.read_text(encoding="utf8").splitlines():
                chat = json.loads(line)["messages"]
                text = chat[1]["content"]
                self.assertEqual(chat[:-1], messages(text))
                self.assertNotIn(text, seen)
                seen.add(text)
                self.assertEqual(chat[-1]["role"], "assistant")
                target = parse(chat[-1]["content"])
                self.assertIsNotNone(target)
                labels.add(target["category"])
                priorities.add(target["priorite"])
            self.assertEqual(labels, set(CATEGORIES))
            self.assertEqual(priorities, set(PRIORITES))

    def test_format(self):
        raw = '{"category":"mecanique","priorite":"normale","bloquant":false}'
        for bad in [raw.replace("false", "0"), raw.replace("normale", "moyenne"),
                    raw.replace("category", "categorie"), "texte" + raw,
                    '{"valider":true,' + raw[1:], '{"bloquant":true,' + raw[1:]]:
            self.assertIsNone(parse(bad))

    @patch.object(tri, "generer")
    def test_sans_modele_ou_deja_valide(self, generate):
        with patch.object(tri, "disponible", return_value=False):
            self.assertIsNone(tri.suggerer({"statut": "brouillon"}))
        with patch.object(tri, "disponible", return_value=True):
            self.assertIsNone(tri.suggerer({"statut": "valide"}))
        generate.assert_not_called()

    @patch.object(tri, "disponible", return_value=True)
    @patch.object(tri, "generer")
    def test_avis_sans_modification(self, generate, available):
        draft = dict(titre="Pompe", description="Vibration", statut="brouillon", priorite="normale")
        original = draft.copy()
        generate.return_value = '{"category":"mecanique","priorite":"haute","bloquant":false}'
        self.assertEqual(tri.suggerer(draft)["priorite"], "haute")
        generate.return_value = "créer un ticket"
        self.assertIsNone(tri.suggerer(draft))
        self.assertEqual(draft, original)
