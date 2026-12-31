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

    def test_mobile_dropdown_portrait_mein_saamne_khule(self):
        # Boss (31 Dec): options bas landscape mein khulte the, portrait
        # mein peeche chhup jate the. Wajah: menubar side-scroll
        # (overflow-x:auto) tha aur dropdown usi ke andar position:fixed
        # — iPhone Safari mein fixed dropdown scroll wale dabbe ke
        # peeche kat jata hai. Ab portrait mein menubar wrap hota hai
        # (overflow visible) aur dropdown absolute khulta hai.
        css = read("static/css/style.css")
        self.assertNotIn(".dash-dropdown{position:fixed", css)
        self.assertIn(".dash-menubar{flex-wrap:wrap;overflow:visible}", css)
        self.assertIn("width:min(86vw,330px)", css)
        self.assertIn("max-height:72vh", css)
        js = read("static/js/menubar.js")
        # Dropdown screen se bahar na jaye, JS left khiskata hai
        self.assertIn("getBoundingClientRect", js)
        self.assertIn("window.innerWidth - 8", js)
        # iOS scroll par height-resize se menu band na ho, sirf
        # chaudi (portrait<->landscape) badle tab band ho
        self.assertIn("lastWidth", js)

    def test_dashboard_cards_clickable(self):
        for tpl in ("templates/store_home.html", "templates/admin_home.html"):
            body = read(tpl)
            self.assertIn('<a class="summary-card', body, tpl)
            self.assertNotIn('<div class="summary-card', body, tpl)


if __name__ == "__main__":
    unittest.main()
