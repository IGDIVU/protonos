import unittest

from app import get_item_emoji


class ItemEmojiTests(unittest.TestCase):
    def test_specific_produce_names_use_matching_emoji(self):
        cases = {
            "Mint": "🍃",
            "Mosambi": "🍊",
            "Orange": "🍊",
            "Palak": "🥬",
            "Pineapple": "🍍",
            "Shimla": "🫑",
            "Sita fal": "🍈",
            "Strawberry": "🍓",
            "Tomato": "🍅",
            "watermelon": "🍉",
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(get_item_emoji(name), expected)

    def test_hindi_and_romanized_hindi_names_are_supported(self):
        cases = {
            "पुदीना": "🍃",
            "मौसंबी": "🍊",
            "पालक": "🥬",
            "शिमला मिर्च": "🫑",
            "सीताफल": "🍈",
            "स्ट्रॉबेरी": "🍓",
            "टमाटर": "🍅",
            "तरबूज": "🍉",
            "प्याज़": "🧅",
            "Tamatar": "🍅",
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(get_item_emoji(name), expected)

    def test_item_matching_uses_word_boundaries(self):
        self.assertEqual(get_item_emoji("Spice mix"), "📦")

    def test_common_items_use_specific_icons(self):
        cases = {
            "Paneer": "🧀",
            "Dahi": "🥣",
            "Butter": "🧈",
            "Egg": "🥚",
            "Fish": "🐟",
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(get_item_emoji(name), expected)


if __name__ == "__main__":
    unittest.main()
