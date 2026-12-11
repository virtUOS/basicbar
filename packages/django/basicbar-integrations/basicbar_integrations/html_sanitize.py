# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Universität Osnabrück (virtUOS)

"""The one HTML allowlist for rich content.

The server is the security boundary: whatever a rich-text editor (or any
client) produces is filtered through this allowlist before it is stored or
rendered server-side. The allowlist mirrors the formatting a basic editor
offers: bold, italic, lists, links, headings (h2/h3) and images. Links may
point anywhere (rel="noopener" is forced); images must come from the app's
own /media/ storage.

``clean_html`` accepts extra tags and attributes per call: that is the
extension point for tools whose editor offers more formats than this shared
subset. The deny-list of those extras and the URL rules stay with this package.
"""
import posixpath
from urllib.parse import unquote

import nh3

ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "ul", "ol", "li", "a", "h2", "h3", "img",
}
ALLOWED_ATTRIBUTES = {"a": {"href"}, "img": {"src", "alt"}}
# External links are allowed; images are pinned to /media/ by _attribute_filter.
ALLOWED_URL_SCHEMES = {"http", "https", "mailto"}


_CONTROL_CHARS = frozenset(chr(c) for c in range(0x20)) | {"\x7f"}  # C0 + DEL


def _has_control_chars(value):
    return any(c in _CONTROL_CHARS for c in value)


def clean_media_url(url):
    """Accept only the app's own media storage: a relative ``/media/…`` path
    whose decoded, normalised form stays inside ``/media/`` — anything else
    becomes "". Percent-encoded dot segments (``%2e%2e``), double encoding
    and backslashes are rejected (basicbar#6), as are C0/DEL control
    characters (e.g. a raw or ``%09``-encoded tab — browsers strip these
    anywhere in a URL before resolving it, so ``normpath`` must never see
    them), a ``?``/``#`` query or fragment (raw or encoded — a trailing
    ``..`` hidden after one is still resolved by the browser; query strings
    on media URLs aren't supported), and anything over 300 characters
    (truncating *after* validation could cut a long, validated path back
    down to a traversal)."""
    url = url or ""
    if len(url) > 300:
        return ""
    if (
        not url.startswith("/media/")
        or url.startswith("//")
        or "\\" in url
        or "?" in url
        or "#" in url
        or _has_control_chars(url)
    ):
        return ""
    decoded = unquote(url)
    if (
        "\\" in decoded
        or "%" in decoded
        or "?" in decoded
        or "#" in decoded
        or _has_control_chars(decoded)
    ):
        return ""
    normalised = posixpath.normpath(decoded)
    if normalised != "/media" and not normalised.startswith("/media/"):
        return ""
    return url


def _attribute_filter(tag, attr, value):
    # Images must be local /media/ URLs; drop any other src (leaves a bare
    # <img>, which the editor never produces). All other attributes pass
    # through the tag/attribute allowlist unchanged.
    if tag == "img" and attr == "src":
        return clean_media_url(value) or None
    return value


# Extras can never unlock active content, inline styles or URL-carrying
# attributes (event handlers: every attribute starting with "on").
FORBIDDEN_EXTRA_TAGS = frozenset({
    "script", "style", "iframe", "object", "embed", "form", "input", "button",
    "textarea", "select", "svg", "math", "base", "link", "meta", "template",
    "noscript",
})
FORBIDDEN_EXTRA_ATTRIBUTES = frozenset({
    "style", "href", "src", "srcset", "srcdoc", "action", "formaction",
    "poster", "background", "xlink:href",
})


def _normalise_extras(extra_tags, extra_attributes):
    """Lower-case and validate the extras; raise ``ValueError`` on a
    forbidden name. Returns ``(tags, attributes)`` as sets / dict of sets."""
    tags = {str(t).lower() for t in (extra_tags or ())}
    for tag in sorted(tags & FORBIDDEN_EXTRA_TAGS):
        raise ValueError(f"Tag not allowed as an extra: {tag!r}")
    attributes = {}
    for tag, attrs in (extra_attributes or {}).items():
        tag = str(tag).lower()
        names = {str(a).lower() for a in attrs}
        for name in sorted(names):
            if name in FORBIDDEN_EXTRA_ATTRIBUTES or name.startswith("on"):
                raise ValueError(f"Attribute not allowed as an extra: {name!r}")
        if tag in FORBIDDEN_EXTRA_TAGS:
            raise ValueError(f"Tag not allowed as an extra: {tag!r}")
        attributes.setdefault(tag, set()).update(names)
    return tags, attributes


def clean_html(html, *, extra_tags=(), extra_attributes=None):
    """Sanitize rich HTML down to the supported formatting subset.

    ``extra_tags`` (iterable of tag names) and ``extra_attributes``
    (``{tag: iterable of attribute names}``) extend the allowlist for this
    call. Names are lower-cased; forbidden ones (see ``FORBIDDEN_EXTRA_*``)
    raise ``ValueError`` — validated first, even for empty ``html``.
    """
    tags, attributes = _normalise_extras(extra_tags, extra_attributes)
    if not html:
        return ""
    allowed_tags = ALLOWED_TAGS
    allowed_attributes = ALLOWED_ATTRIBUTES
    if tags or attributes:
        allowed_tags = ALLOWED_TAGS | tags
        allowed_attributes = {t: set(a) for t, a in ALLOWED_ATTRIBUTES.items()}
        for tag, names in attributes.items():
            allowed_attributes.setdefault(tag, set()).update(names)
    return nh3.clean(
        html,
        tags=allowed_tags,
        attributes=allowed_attributes,
        url_schemes=ALLOWED_URL_SCHEMES,
        link_rel="noopener",
        attribute_filter=_attribute_filter,
    )
