"""Free text typed by the staff, in fields Frappe Health stores without cleaning.

Its Desk pages (Patient History) print these fields as HTML, so a tag typed in the app would run in the browser
of whoever opens the page. The text is kept escaped, and read back as it was typed.
"""

import html


def escape(value):
	return html.escape(str(value or ""), quote=False)


def unescape(value):
	return html.unescape(value or "")
