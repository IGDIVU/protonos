"""Menu dropdown click/tap se khule — hover-only mobile par dead tha.

Boss ka screenshot (31 Dec): Store Dashboard par Stock Transfer (Issue) /
Purchase options par click karne se kuch nahi hota tha. Wajah: dropdown
sirf :hover/:focus-within se khulta tha, click handler tha hi nahi.
"""
import unittest


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class MenubarClickTests(unittest.TestCase):
    def test_click_handler_maujood(self):
        js = read("static/js/menubar.js")
        self.assertIn("addEventListener('click'", js)
        self.assertIn("classList.toggle('open'", js)
        self.assertIn("aria-expanded", js)
        # Bahar click / Escape par band
        self.assertIn("closest('.dash-menu')", js)
        self.assertIn("Escape", js)

    def test_menubar_js_load_hota_hai(self):
        self.assertIn("js/menubar.js", read("templates/_menubar.html"))

    def test_open_class_se_dropdown_dikhe(self):
        css = read("static/css/style.css")
        self.assertIn(".dash-menu.open .dash-dropdown{display:block}", css)
        # Hover sirf asal mouse par, touch par nahi
        self.assertIn("@media (hover:hover) and (pointer:fine)", css)
        # Purana hover-only rule gaya
        self.assertNotIn(
            ".dash-menu:hover .dash-dropdown,.dash-menu:focus-within", css)

    def test_mobile_dropdown_fixed_aur_scroll(self):
        css = read("static/css/style.css")
        self.assertIn(".dash-dropdown{position:fixed", css)
        self.assertIn("max-height:72vh", css)
        js = read("static/js/menubar.js")
        # Mobile par button ke neeche position JS se set hoti hai
        self.assertIn("getBoundingClientRect", js)
        self.assertIn("window.innerWidth <= 640", js)

    def test_dashboard_cards_clickable(self):
        for tpl in ("templates/store_home.html", "templates/admin_home.html"):
            body = read(tpl)
            self.assertIn('<a class="summary-card', body, tpl)
            self.assertNotIn('<div class="summary-card', body, tpl)


if __name__ == "__main__":
    unittest.main()
