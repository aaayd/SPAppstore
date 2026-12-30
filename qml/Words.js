// SPAppstore - the words of another language. The program is written in English, the service too, and stays so: a text is only
// translated when it is drawn (tr() in Store.qml). So the English text is the key in lang/<id>.json, see docs/translating.md:
//   #1  a number    %1  anything, left as it is (a name, a version)    $1  a text that is translated on its own
// What has no translation is shown in English.
.pragma library

function escaped(t) { return t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") }

// gets a language file ready to be asked
function read(file) {
    var d = { "exact": {}, "patterns": [], "plural": file.plural || "", "join": file.join !== undefined ? file.join : " ", "seen": {}, "count": 0 }
    for (var key in file.words) {
        var marks = key.match(/[#%$]\d/g)
        if (!marks) { d.exact[key] = file.words[key]; continue }
        // neither goes on into the next sentence, and a name not into what comes after a bar
        var expression = key.split(/([#%$]\d)/).map(function (part) {
            return !/^[#%$]\d$/.test(part) ? escaped(part) : part.charAt(0) === "#" ? "(\\d+)" : part.charAt(0) === "%" ? "((?:(?!\\. [A-Z]|  \\|  )[^\\n])+?)" : "((?:(?!\\. [A-Z])[^\\n])+)"
        }).join("")
        d.patterns.push({ "fits": new RegExp("^" + expression + "$"), "marks": marks, "to": file.words[key], "weight": key.length - 2 * marks.length, "at": d.patterns.length })
    }
    d.patterns.sort(function (a, b) { return b.weight - a.weight || a.at - b.at })          // the one that says most comes first
    return d
}

// which form of a word goes with the number. rule: a name, or a list: what the numbers of each form look like, but for the last
function form(rule, n) {
    if (typeof rule !== "string") {
        try { for (var i = 0; i < rule.length; i++) if (new RegExp(rule[i]).test(String(n))) return i } catch (e) { }       // the user's own file can hold anything
        return rule.length
    }
    if (rule === "pl") return n === 1 ? 0 : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? 1 : 2
    if (rule === "ru") return n % 10 === 1 && n % 100 !== 11 ? 0 : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? 1 : 2
    return n === 1 ? 0 : 1
}

function fill(d, to, marks, found, depth) {
    var values = {}, n = -1
    for (var i = 0; i < marks.length; i++) {
        values[marks[i]] = marks[i].charAt(0) === "$" ? find(d, found[i + 1], depth + 1) : found[i + 1]
        if (n < 0 && marks[i].charAt(0) === "#") n = parseInt(found[i + 1], 10)
    }
    if (typeof to !== "string") to = to[Math.min(form(d.plural, n), to.length - 1)]
    return to.replace(/[#%$]\d/g, function (mark) { return values[mark] !== undefined ? values[mark] : mark })
}

function find(d, text, depth) {
    if (d.exact.hasOwnProperty(text)) return d.exact[text]
    if (depth > 6) return text
    if (text.indexOf("\n") >= 0) return text.split("\n").map(function (line) { return find(d, line, depth + 1) }).join("\n")
    for (var i = 0; i < d.patterns.length; i++) {
        var found = d.patterns[i].fits.exec(text)
        if (found) return fill(d, d.patterns[i].to, d.patterns[i].marks, found, depth)
    }
    var parts = text.replace(/([.!?]) +(?=["A-Z0-9])/g, "$1\n").split("\n")          // each sentence on its own
    if (parts.length < 2) return text
    return parts.map(function (part) { return find(d, part, depth + 1) }).reduce(function (before, part) {
        return before + (/[ -~]$/.test(before) ? " " : d.join) + part          // Chinese puts no space after its own full stop, but one belongs after an English one
    })
}

function say(d, text) {
    if (!text) return text
    if (d.seen.hasOwnProperty(text)) return d.seen[text]
    if (++d.count > 600) { d.seen = {}; d.count = 0 }          // how much is downloaded is another text each time
    return d.seen[text] = find(d, text, 0)
}

// which of the languages (their ids) is the one the unit speaks; names: what it calls its own, like pl_PL or zh-Hans-CN
function pick(names, ids) {
    for (var i = 0; i < names.length; i++) {
        var name = String(names[i]).replace(/_/g, "-").toLowerCase()
        for (var k = 0; k < ids.length; k++) if (ids[k].toLowerCase() === name) return ids[k]
        if (/^zh\b/.test(name)) name = /^zh-(hant|tw|hk|mo)/.test(name) ? "zh-hant" : "zh-hans"          // two ways of writing
        for (k = 0; k < ids.length; k++) if (ids[k].toLowerCase() === name) return ids[k]
        for (k = 0; k < ids.length; k++) if (name.split("-")[0] !== "zh" && ids[k].toLowerCase().split("-")[0] === name.split("-")[0]) return ids[k]
        if (/^(no|nn)\b/.test(name) && ids.indexOf("nb") >= 0) return "nb"          // Norwegian has more than one name
    }
    return ""
}
