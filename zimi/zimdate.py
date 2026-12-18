"""The date a ZIM file name ends in, written once for every Python reader.

Kiwix dates a build to the month (``2026-07``) and reissues the month under a
letter (``2026-07b``). StreetZim dates to the day (``2026-09-08``), also with
a reissue letter. The letter stays part of the date, so a plain month orders
before its reissues. The browser's copy is ``ZIM_DATE_SRC`` in static/app.js.
"""

import re

#: ``2026-07`` or ``2026-07b``, as source text to embed in a larger pattern
ZIM_DATE = r"\d{4}-\d{2}[a-z]?"
#: ``2026-09-08`` or ``2026-09-08a``
ZIM_DAY = r"\d{4}-\d{2}-\d{2}[a-z]?"

#: a whole string that is one month date
ZIM_DATE_ONLY_RE = re.compile(r"^" + ZIM_DATE + r"$")
#: the month date a file name ends in (captured), before ``.zim``
ZIM_DATE_FILE_RE = re.compile(r"(" + ZIM_DATE + r")\.zim$")
#: the same with the underscore that joins it to the name
ZIM_DATE_SUFFIX_RE = re.compile(r"_(" + ZIM_DATE + r")\.zim$")
