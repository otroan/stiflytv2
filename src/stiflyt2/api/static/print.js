// A page that is printed from a button of its own (a route card, a sheet of signs): in a file, as no page may run a
// script written into it (the content security policy, `api/limits.py`).
"use strict";
for (const button of document.querySelectorAll("button[data-print]")) button.addEventListener("click", () => print());
