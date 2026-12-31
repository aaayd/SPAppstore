// SPAppstore - test of qml/Markdown.js, the reader of the pages that authors write. node tests/markdown.js; a few seconds.
"use strict"
var fs = require("fs"), path = require("path"), vm = require("vm")
var M = {}
vm.createContext(M)
vm.runInContext(fs.readFileSync(path.join(__dirname, "..", "qml", "Markdown.js"), "utf8").replace(/^\.pragma library/m, ""), M)
var good = 0, all = 0
function check(what, ok, more) { all++; if (ok) good++; console.log((ok ? "ok    " : "FAIL  ") + what + (ok ? "" : "  -> " + JSON.stringify(more))) }
function same(what, got, want) { check(what, JSON.stringify(got) === JSON.stringify(want), got) }
function kinds(t) { return M.read(t).map(function (b) { return b.kind }).join(" ") }

same("words: bold, italic and code", M.words("a **b** *c* `d`", "#1"), 'a <b>b</b> <i>c</i> <font color="#1">d</font>')
same("words: both at once, and with underlines", M.words("***x*** __y__ _z_"), "<i><b>x</b></i> <b>y</b> <i>z</i>")
same("words: underlines and stars within words stay", M.words("spappstore_repo_tool 2*3*4 a * b"), "spappstore_repo_tool 2<i>3</i>4 a * b")
same("words: a link is its words", M.words("see [the **docs**](https://x.y/(z)) and <https://a.b>"), "see the <b>docs</b> and https://a.b")
same("words: what looks like a tag is text", M.words('<script>x</script> <img src="file:///x"> & &lt;'), '&lt;script&gt;x&lt;/script&gt; &lt;img src="file:///x"&gt; &amp; &lt;')
same("words: code keeps its stars, tags and backslashes", M.words("`**a** <b> \\*`", "#1"), '<font color="#1">**a** &lt;b&gt; \\*</font>')
same("words: a backslash takes a sign its meaning", M.words("\\*no\\* \\<b\\>"), "*no* &lt;b&gt;")

same("headings, of both kinds", M.read("# A #\nB\n---\n## C *d*").map(function (b) { return [b.kind, b.level, b.raw] }), [["head", 1, "A"], ["head", 2, "B"], ["head", 2, "C d"]])
same("lines are one paragraph, up to an empty one", M.read("a\nb\n\nc  \nd").map(function (b) { return b.text }), ["a b", "c<br>d"])
same("lists: depth, numbers, ticks, and an item that goes on", M.read("- a\n  b\n  - c\n1. d\n- [x] e\n- [ ] f").map(function (b) { return [b.depth, b.sign, b.text] }),
     [[0, "\u2022", "a b"], [1, "\u2022", "c"], [0, "1.", "d"], [0, "\u2713", "e"], [0, "\u2022", "f"]])
same("quotes, and GitHub's notes", M.read("> a\n> b\n\n> [!WARNING]\n> c").map(function (b) { return [b.kind, b.text] }), [["quote", "a b"], ["quote", "<b>Warning</b><br>c"]])
same("code as it is", M.read("```c\n# <b> **x**\n\n- y\n```\nz").map(function (b) { return [b.kind, b.text] }), [["code", "# <b> **x**\n\n- y"], ["text", "z"]])
same("code without an end", kinds("```\na\nb"), "code")
same("lines across", kinds("a\n\n---\n\n* * *\nb"), "text line line text")
same("a table", M.read("| A | B |\n|---|:-:|\n| 1 | **2** |\nend").map(function (b) { return b.cells || b.text }), [["A", "B"], ["1", "<b>2</b>"], "end"])
same("remarks are hidden", M.read("a <!-- b --> c\n<!-- d\ne -->\nf").map(function (b) { return b.text }), ["a  c", "f"])
same("where links go is hidden", kinds("[x]: https://y.z\na"), "text")

function refs(t) { return M.read(t).filter(function (b) { return b.kind === "pictures" }).map(function (b) { return b.list.map(function (p) { return p.ref }) }) }
same("pictures: one after the other are one strip, also over empty lines", refs("![a](1.png)\n![b](2.png)\n\n![c](<3.png>) ![d](4.png \"t\")"), [["1.png", "2.png", "3.png", "4.png"]])
same("pictures: text between them makes two", refs("![a](1.png)\nx\n\n![b](2.png)"), [["1.png"], ["2.png"]])
same("pictures: HTML's, in the middle", refs('<p align="center">\n  <img src="1.png" alt="x" width="300">\n</p>'), [["1.png"]])
same("pictures: one that is a link", refs("[![a](1.png)](https://x.y)"), [["1.png"]])
same("pictures: among words, in a list and in a table", refs("see ![a](1.png) here\n- b ![b](2.png)\n\n|A|B|\n|-|-|\n|![](3.png)|![](4.png)|"), [["1.png"], ["2.png"], ["3.png", "4.png"]])
same("pictures: the words around them stay", M.read("see ![a](1.png) here")[0].text, "see  here")

var log = M.versions(M.read("# Changelog\n\n## Unreleased\n- x\n\n## [3.6.0] - 2026-12-28\n### Added\n- a\n\n## v3.5.0\n- b\n## 3.4.4\n- c\n## Older ones\n- d"))
same("changes: by version", log.map(function (v) { return [v.version, v.blocks.length] }), [["3.6.0", 2], ["3.5.0", 1], ["3.4.4", 1]])
function news(offered) { return M.news(log, offered).map(function (v) { return v.version }) }
same("changes: only the version that is offered", news("3.6.0"), ["3.6.0"])
same("changes: also when the list has a newer one already", news("3.5.0"), ["3.5.0"])
same("changes: one that is not listed gets the newest", news("9.9"), ["3.6.0"])
same("changes: an empty list", M.news([], "2").length, 0)
same("changes: a year or a sentence is no version", [M.versionIn("Plans for 2027"), M.versionIn("2"), M.versionIn("Version 1.2.0-beta (old)")], ["", "2", "1.2.0-beta"])

// ---- texts that are wrong on purpose: always an end, soon, and never a tag of theirs
var K = 65536, slow = [], leaks = [], tag = /<(?!\/?(?:b|i|font|br)\b)|<font (?!color="#[0-9a-f]+">)/
function rep(s) { return new Array(Math.ceil(K / s.length) + 1).join(s).substring(0, K) }
var nasty = ["*", "**a ", "_a", "`", "``a", "[", "[a](", "![", "![a](", "![a](b)", "<", "<p ", "<img ", "<img src=\"", "<!--", "<!-- -->", "|", "|-", "a|b\n-|-\n", "- ", "- a\n", "> ", "> a\n", "#", "# ", "\\", "~~", "```\n", "(", "[a](((((", "\n", " ", " \n",
             "&", "&lt;", "&amp;lt;b&amp;gt;", "\u0001", "\u00010\u0002", "`\\*`", "<b onclick=\"x\">", "**<b>**", "  - a\n    ", "=\n", "a\n=\n", "1. ![x](y)\n"].map(rep)
var parts = ["*", "**", "_", "`", "```", "[", "]", "(", ")", "![", "<", ">", "<b>", "<img src=\"x\">", "<font color=\"red\">", "|", "-", "\n", "\n\n", " ", "#", "a", "b", "\\", "&", "<!--", "-->", "> ", "- ", "\u0001", "\u0002", "0", "</b>"], seed = 7
function rnd(n) { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 65536) % n }
for (var i = 0; i < 4000; i++) { var t = ""; for (var k = rnd(60); k >= 0; k--) t += parts[rnd(parts.length)]; nasty.push(t) }
nasty.forEach(function (t) {
    var b, took = []
    do {                                               // a PC that is busy with something else holds up one reading, not three in a row
        var start = Date.now()
        b = M.read(t)
        M.versions(b)
        took.push(Date.now() - start)
    } while (took[took.length - 1] > 700 && took.length < 3)
    if (took[took.length - 1] > 700) slow.push([t.substring(0, 12), took])
    b.forEach(function (x) { if (x.kind !== "code") (x.cells || [x.text || ""]).forEach(function (y) { if (tag.test(y)) leaks.push([t.substring(0, 60), y.substring(0, 80)]) }) })
    if (b.length > 402) leaks.push([t.substring(0, 12), b.length])
})
check("nasty texts of 64 kB are read in time", slow.length === 0, slow)
check("no tag of theirs comes through, and not too many blocks", leaks.length === 0, leaks.slice(0, 5))
console.log(good + " of " + all + " checks passed")
process.exit(good === all ? 0 : 1)
