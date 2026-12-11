# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Universität Osnabrück (virtUOS)
from django.test import SimpleTestCase

from basicbar_integrations.html_sanitize import clean_html, clean_media_url


class HtmlSanitizeTests(SimpleTestCase):
    def test_keeps_supported_formatting(self):
        html = "<p>Hi <strong>bold</strong> <em>it</em></p><ul><li>a</li></ul>"
        self.assertEqual(clean_html(html), html)

    def test_allows_headings_h2_h3_but_drops_h1(self):
        self.assertEqual(clean_html("<h1>a</h1><h2>b</h2><h3>c</h3>"), "a<h2>b</h2><h3>c</h3>")

    def test_keeps_external_link_and_forces_rel_noopener(self):
        self.assertEqual(
            clean_html('<a href="https://example.org">x</a>'),
            '<a href="https://example.org" rel="noopener">x</a>',
        )

    def test_strips_javascript_href(self):
        self.assertNotIn("javascript", clean_html('<a href="javascript:alert(1)">x</a>'))

    def test_keeps_media_image(self):
        self.assertEqual(
            clean_html('<img src="/media/a.png" alt="x">'), '<img src="/media/a.png" alt="x">'
        )

    def test_drops_external_image_src(self):
        self.assertNotIn("evil", clean_html('<img src="https://evil/x.png">'))

    def test_removes_scripts_and_event_handlers(self):
        self.assertEqual(clean_html('<p onclick="x">hi<script>bad()</script></p>'), "<p>hi</p>")

    def test_empty_input_returns_empty_string(self):
        self.assertEqual(clean_html(""), "")
        self.assertEqual(clean_html(None), "")

    def test_clean_media_url_accepts_only_local_media(self):
        self.assertEqual(clean_media_url("/media/x.png"), "/media/x.png")
        self.assertEqual(clean_media_url("https://evil/x.png"), "")
        self.assertEqual(clean_media_url("/media/../etc/passwd"), "")
        self.assertEqual(clean_media_url("//evil/x.png"), "")

    def test_clean_media_url_rejects_encoded_path_traversal(self):
        for url in (
            "/media/%2e%2e/api/whoami/",
            "/media/.%2E/x",
            "/media/%2E%2E/x",
            "/media/%252e%252e/x",
            "/media/..%2fapi",
            "/media/a\\..\\b",
            "/media/a/../../api",
            "//evil.example/media/x",
            "https://evil.example/media/x",
        ):
            self.assertEqual(clean_media_url(url), "", url)

    def test_clean_media_url_keeps_valid_paths(self):
        self.assertEqual(clean_media_url("/media/rich/abc.png"), "/media/rich/abc.png")
        self.assertEqual(
            clean_media_url("/media/products/Kuche2.jpeg"), "/media/products/Kuche2.jpeg"
        )
        self.assertEqual(clean_media_url("/media/rich/a%20b.png"), "/media/rich/a%20b.png")
        self.assertEqual(clean_media_url("/media/rich/gr%C3%BC%C3%9F.png"), "/media/rich/gr%C3%BC%C3%9F.png")

    def test_clean_html_drops_img_src_with_encoded_traversal(self):
        self.assertNotIn("api", clean_html('<img src="/media/%2e%2e/api/">'))

    def test_clean_media_url_rejects_control_characters(self):
        for url in (
            "/media/.\t./api/",
            "/media/.\n./api/",
            "/media/%2e\r%2e/api/",
            "/media/%09",
        ):
            self.assertEqual(clean_media_url(url), "", repr(url))

    def test_clean_media_url_rejects_query_or_fragment(self):
        for url in (
            "/media/..?x",
            "/media/.%2e?x",
            "/media/%2e%2e#f",
            "/media/rich/a.png?v=1",
        ):
            self.assertEqual(clean_media_url(url), "", url)

    def test_clean_media_url_rejects_over_length_url_instead_of_truncating(self):
        # Validated-then-truncated would cut this back down to ".../../..zzz"
        # which normalises outside /media/ — must be rejected outright.
        url = "/media/" + "a" * 287 + "/../..zzz"
        self.assertEqual(len(url), 303)
        self.assertEqual(clean_media_url(url), "")

    def test_clean_html_drops_img_src_with_encoded_control_char(self):
        self.assertNotIn("api", clean_html('<img src="/media/.&#9;./api/whoami/">'))

    def test_extra_tags_are_kept_only_when_requested(self):
        html = "<p>H<sub>2</sub>O <u>x</u></p>"
        self.assertEqual(clean_html(html), "<p>H2O x</p>")
        self.assertEqual(clean_html(html, extra_tags={"sub", "u"}), html)

    def test_extra_tags_strip_unlisted_attributes(self):
        html = '<table><tbody><tr><th>a</th><td colspan="2" style="x">b</td></tr></tbody></table>'
        self.assertEqual(
            clean_html(html, extra_tags={"table", "tbody", "tr", "th", "td"}),
            "<table><tbody><tr><th>a</th><td>b</td></tr></tbody></table>",
        )

    def test_extra_attributes_per_tag(self):
        html = '<p>x<span data-footnote="" class="c">note</span></p>'
        self.assertEqual(
            clean_html(html, extra_tags={"span"}, extra_attributes={"span": {"data-footnote"}}),
            '<p>x<span data-footnote="">note</span></p>',
        )

    def test_extra_attributes_merge_with_base_attributes(self):
        out = clean_html(
            '<a href="https://example.org" title="t">x</a>', extra_attributes={"a": {"title"}}
        )
        self.assertIn('href="https://example.org"', out)
        self.assertIn('title="t"', out)
        self.assertIn('rel="noopener"', out)

    def test_extras_accept_any_iterable_and_case(self):
        self.assertEqual(clean_html("<p><u>x</u></p>", extra_tags=["U"]), "<p><u>x</u></p>")
        self.assertEqual(
            clean_html('<p><span data-x="1">x</span></p>', extra_tags=("span",),
                       extra_attributes={"SPAN": ["DATA-X"]}),
            '<p><span data-x="1">x</span></p>',
        )

    def test_extra_tags_rejects_active_content(self):
        for tag in ("script", "style", "iframe", "object", "embed", "form", "input", "svg", "SCRIPT"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                clean_html("<p>x</p>", extra_tags={tag})

    def test_extra_attributes_rejects_handlers_and_urls(self):
        for attr in ("onclick", "ONLOAD", "style", "href", "src", "srcdoc", "action", "formaction"):
            with self.subTest(attr=attr), self.assertRaises(ValueError):
                clean_html("<p>x</p>", extra_attributes={"p": {attr}})

    def test_base_rules_still_apply_with_extras(self):
        out = clean_html(
            '<img src="https://evil/x.png"><a href="javascript:alert(1)">x</a><u onclick="y">z</u>',
            extra_tags={"u"},
        )
        self.assertNotIn("evil", out)
        self.assertNotIn("javascript", out)
        self.assertNotIn("onclick", out)
        self.assertIn("<u>z</u>", out)

    def test_empty_input_with_extras_returns_empty_string(self):
        self.assertEqual(clean_html("", extra_tags={"u"}), "")
        self.assertEqual(clean_html(None, extra_tags={"u"}), "")

    def test_extras_reject_names_outside_safe_set(self):
        for tag in ("xmp", "plaintext", "noembed", "noframes", "video", "option", "marquee", "h1", "a2"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                clean_html("<p>x</p>", extra_tags={tag})
        for attr in ("rel", "ping", "cite", "class", "id", "name", "data", "data-", "data-X y", "data-x\n", "*"):
            with self.subTest(attr=attr), self.assertRaises(ValueError):
                clean_html("<p>x</p>", extra_attributes={"p": {attr}})

    def test_extra_attributes_reject_wildcard_tag_key(self):
        with self.assertRaises(ValueError):
            clean_html("<p>x</p>", extra_attributes={"*": {"title"}})

    def test_every_safe_extra_combination_is_accepted_by_nh3(self):
        from basicbar_integrations import html_sanitize
        attrs = sorted(html_sanitize.SAFE_EXTRA_ATTRIBUTES) + ["data-x"]
        tags = sorted(html_sanitize.ALLOWED_TAGS | html_sanitize.SAFE_EXTRA_TAGS)
        attr_html = " ".join(f'{a}="1"' for a in attrs)
        doc = "".join(f"<{t} {attr_html} onclick=\"x()\">x</{t}>" for t in tags)
        out = clean_html(
            doc,
            extra_tags=html_sanitize.SAFE_EXTRA_TAGS,
            extra_attributes={t: attrs for t in tags},
        )
        self.assertIsInstance(out, str)
        self.assertNotIn("onclick", out)
        self.assertNotIn("<script", out)
        for tag in tags:
            for attr in attrs:
                with self.subTest(tag=tag, attr=attr):
                    self.assertIsInstance(
                        clean_html(f'<{tag} {attr}="1">x</{tag}>', extra_tags=html_sanitize.SAFE_EXTRA_TAGS,
                                   extra_attributes={tag: {attr}}),
                        str,
                    )

    def test_extra_attributes_reject_unknown_tag_key(self):
        with self.assertRaises(ValueError):
            clean_html("<p>x</p>", extra_attributes={"video": {"title"}})

    def test_extras_validated_even_for_empty_html(self):
        with self.assertRaises(ValueError):
            clean_html("", extra_tags={"script"})
        with self.assertRaises(ValueError):
            clean_html(None, extra_attributes={"a": {"rel"}})

    def test_string_extras_raise_type_error(self):
        with self.assertRaises(TypeError):
            clean_html("<p>x</p>", extra_tags="u")
        with self.assertRaises(TypeError):
            clean_html("<p>x</p>", extra_attributes={"span": "data-x"})
        with self.assertRaises(TypeError):
            clean_html("<p>x</p>", extra_attributes="span")

    def test_safe_table_attributes_can_be_enabled(self):
        html = '<table><tbody><tr><td colspan="2">b</td></tr></tbody></table>'
        self.assertEqual(
            clean_html(html, extra_tags={"table", "tbody", "tr", "td"},
                       extra_attributes={"td": {"colspan"}}),
            html,
        )

    def test_module_allowlists_are_not_mutated_by_extras(self):
        from basicbar_integrations import html_sanitize
        tags_before = set(html_sanitize.ALLOWED_TAGS)
        attrs_before = {k: set(v) for k, v in html_sanitize.ALLOWED_ATTRIBUTES.items()}
        clean_html("<p>x</p>", extra_tags={"u"}, extra_attributes={"a": {"title"}})
        self.assertEqual(set(html_sanitize.ALLOWED_TAGS), tags_before)
        self.assertEqual({k: set(v) for k, v in html_sanitize.ALLOWED_ATTRIBUTES.items()}, attrs_before)
