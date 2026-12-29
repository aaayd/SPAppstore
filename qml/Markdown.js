// SPAppstore - reads Markdown, as the author of an app wrote it, into the blocks that Markdown.qml shows.
//
// The unit's Qt 5.1 knows no Markdown. The text comes from a stranger: nothing of it reaches Qt as markup. All that
// looks like a tag is made harmless first, and the few tags in the result are written here. Whatever is not known is
// shown as it was typed, so a page is never empty for a mistake in it.
// It goes through the text line by line, and never back: a long or a nasty one takes no longer than others of its size.
.pragma library

var MOST = 400                     // blocks; what is after them is left out, and that is said
var LINE = 2000                    // characters of a line

function safe(t) { return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }

// what HTML pages on GitHub are full of: the pictures are taken, the other tags left out, all else stays as text
function html(t) {
    if (t.indexOf("<") < 0) return t
    var parts = t.split("`")                                 // not in `code`
    for (var i = 0; i < parts.length; i += parts.length % 2 ? 2 : 1) parts[i] = tags(parts[i])
    return parts.join("`")
}
function tags(t) {
    return t.replace(/<br ?\/?>/gi, "\n").replace(/<img [^>]{0,600}>/gi, function (tag) {
        var src = / src="([^"<>]{1,400})"/i.exec(tag), alt = / alt="([^"\]]{0,200})"/i.exec(tag)
        return src ? "![" + (alt ? alt[1].replace(/\[/g, "") : "") + "](" + src[1] + ")" : ""
    }).replace(/<\/?(?:p|div|center|span|a|b|i|em|strong|sub|sup|kbd|picture|source|details|summary|table|thead|tbody|tr|td|th|ul|ol|li|h[1-6]|hr)(?: [^>]{0,600})?>/gi, "")
}

// (\x60 is `, which tests/names.py would take for a script that is newer than this Qt)
// the words of a line: **bold**, *italic*, ~~gone~~, `code`, [a link](address). For Text.StyledText.
function words(t, codeColor) {
    var out = "", kept = []
    function keep(x) { kept.push(x); return "\u0001" + (kept.length - 1) + "\u0002" }
    t = t.replace(/[\u0000-\u0008\u000b-\u001f]/g, " ")
    t = t.replace(/\\([\\\x60*_{}\[\]()#+\-.!|<>~])/g, function (all, c) { return keep(safe(c)) })
    t = t.replace(/(\x60{1,2})([^\x60]{1,600})\1/g, function (all, q, c) { return keep("<font color=\"" + (codeColor || "#d7e3f8") + "\">" + safe(c.replace(/\u0001\d+\u0002/g, function (k) { return "\\" + unescape_(kept[parseInt(k.substring(1))]) })) + "</font>") })
    t = t.replace(/!\[([^\]]{0,400})\](?:\([^()]{0,600}\)|\[[^\[\]]{0,100}\])/g, "$1")         // one that cannot be shown: what it shows
    t = t.replace(/\[([^\[\]]{1,400})\]\((?:[^()]|\([^()]{0,200}\)){0,600}\)/g, "$1").replace(/\[([^\[\]]{1,400})\]\[[^\[\]]{0,100}\]/g, "$1")
    t = t.replace(/<(https?:\/\/[^<> ]{1,400})>/g, "$1")
    t = safe(t).replace(/&amp;(amp|lt|gt|quot|nbsp|copy);/g, "&$1;")
    t = t.replace(/\*\*([^*\s](?:[^*]{0,600}[^*\s])?)\*\*/g, "<b>$1</b>").replace(/(^|[^\w])__([^_\s](?:[^_]{0,600}[^_\s])?)__(?!\w)/g, "$1<b>$2</b>")
    t = t.replace(/\*([^*\s](?:[^*]{0,600}[^*\s])?)\*/g, "<i>$1</i>").replace(/(^|[^\w])_([^_\s](?:[^_]{0,600}[^_\s])?)_(?!\w)/g, "$1<i>$2</i>")
    t = t.replace(/~~([^~]{1,600})~~/g, "$1")
    t = t.replace(/&copy;/g, "\u00a9").replace(/\n/g, "<br>")
    return t.replace(/\u0001(\d+)\u0002/g, function (all, n) { return kept[parseInt(n)] })
}
function unescape_(t) { return t.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&") }
function plain(t) { return unescape_(words(t).replace(/<[^>]*>/g, "")) }

// the pictures of a line that holds nothing else, or null. A picture may be a link: [![words](picture)](address)
function pictures(t) {
    var out = [], one = /^\s*(?:\[\s*)?!\[([^\]]{0,400})\]\(\s*<?([^()<>\s]{1,400})>?(?:\s+"[^"]{0,200}")?\s*\)(?:\s*\]\([^()]{0,600}\))?/, m
    while (t.replace(/\s/g, "") !== "") {
        m = one.exec(t)
        if (!m || out.length >= 24) return null
        out.push({ "alt": m[1], "ref": m[2] })
        t = t.substring(m[0].length)
    }
    return out.length > 0 ? out : null
}

// takes the pictures out of a line that has words, too, and adds them to list
function pull(t, list) {
    if (t.indexOf("![") < 0) return t
    return t.replace(/!\[([^\]]{0,400})\]\(\s*<?([^()<>\s]{1,400})>?(?:\s+"[^"]{0,200}")?\s*\)/g, function (all, alt, ref) {
        if (list.length >= 24) return alt
        list.push({ "alt": alt, "ref": ref })
        return ""
    })
}

function cells(line) {
    var t = line.replace(/^\s*\|/, "").replace(/\|\s*$/, "").split("|"), out = []
    for (var i = 0; i < t.length && i < 5; i++) out.push(t[i].replace(/^\s+|\s+$/g, ""))
    return out
}

// -> [{ kind: "head" (level), "text", "item" (depth, sign), "quote", "code", "line", "pictures" (list), "row" (cells, head), "more" }]
// text: for Text.StyledText, but in "code", which is shown as it is. raw: a heading as it was typed.
function read(source) {
    var out = [], text = [], shots = null, fence = "", code = [], hidden = false
    var lines = ("" + source).replace(/^\ufeff/, "").replace(/\r\n?/g, "\n").split("\n")
    function add(b) { if (out.length < MOST) out.push(b); else if (out.length === MOST) out.push({ "kind": "more" }) }
    function endText() {
        if (text.length === 0) return
        var t = "", whole = text
        text = []
        for (var i = 0; i < whole.length; i++) t += whole[i].replace(/ {2,}$|\\$/, "\n").replace(/^\s+/, "") + (i + 1 < whole.length && !/ {2,}$|\\$/.test(whole[i]) ? " " : "")
        t = t.replace(/\s+$/, "")
        var list = [], rest = pull(t, list)
        if (rest.replace(/[\s\[\]]/g, "") !== "") add({ "kind": "text", "text": words(rest) })
        if (list.length > 0) add({ "kind": "pictures", "list": list })
    }
    function end() { endText(); if (shots) { add({ "kind": "pictures", "list": shots }); shots = null } }

    for (var n = 0; n < lines.length && out.length <= MOST; n++) {
        var line = lines[n].substring(0, LINE).replace(/\t/g, "    "), m
        if (fence !== "") {                                  // in a block of code all is as it is, up to its end
            if (line.replace(/^\s+/, "").indexOf(fence) === 0) { fence = ""; add({ "kind": "code", "text": code.join("\n") }); code = [] }
            else if (code.length < 200) code.push(line)
            continue
        }
        if (hidden) {                                        // <!-- a remark, which may go on for some lines -->
            if (line.indexOf("-->") < 0) continue
            hidden = false; line = line.substring(line.indexOf("-->") + 3)
        }
        for (var from = line.indexOf("<!--"); from >= 0; from = line.indexOf("<!--")) {
            var to = line.indexOf("-->", from)
            if (to < 0) { hidden = true; line = line.substring(0, from) } else line = line.substring(0, from) + line.substring(to + 3)
        }
        m = /^ {0,3}(\x60\x60\x60+|~~~+)/.exec(line)
        if (m) { end(); fence = m[1]; continue }
        if (/^ {0,3}\[[^\]]{1,200}\]:\s*\S/.test(line)) continue       // where a [link][name] goes to
        var had = line
        line = html(line)
        if (/^\s*$/.test(line)) {                            // an empty line ends what was before, but not a row of pictures
            if (had === line || /<\/p>|<\/div>|<hr/i.test(had)) endText()
            continue
        }
        var pics = pictures(line)
        if (pics) { endText(); shots = shots ? shots.concat(pics) : pics; continue }
        if (shots) end()
        m = /^ {0,3}(#{1,6})\s+(.*?)[\s#]*$/.exec(line)
        if (m) { end(); if (m[2] !== "") add({ "kind": "head", "level": m[1].length, "text": words(m[2]), "raw": plain(m[2]) }); continue }
        if (text.length === 1 && /^ {0,3}(=+|-{2,})\s*$/.test(line)) {                // a heading by the line under it
            var t = text[0]; text = []
            add({ "kind": "head", "level": /=/.test(line) ? 1 : 2, "text": words(t), "raw": plain(t) }); continue
        }
        if (/^ {0,3}([-*_])( *\1){2,}\s*$/.test(line)) { end(); add({ "kind": "line" }); continue }
        m = /^( *)([-*+]|\d{1,4}[.)])\s+(.*)$/.exec(line)
        if (m) {
            end()
            var item = [m[3]]
            while (n + 1 < lines.length && item.length < 60 && /^ +\S/.test(lines[n + 1]) && !/^ *([-*+]|\d{1,4}[.)])\s/.test(lines[n + 1]) && !/^\s*(\x60\x60\x60|~~~|!\[|<)/.test(lines[n + 1])) item.push(lines[++n].substring(0, LINE).replace(/^\s+/, ""))
            var said = item.join(" "), box = /^\[([ xX])\]\s+/.exec(said)
            if (box) said = said.substring(box[0].length)
            var shown = []
            said = pull(html(said), shown)
            add({ "kind": "item", "depth": Math.min(3, Math.floor(m[1].length / 2)), "sign": box && box[1] !== " " ? "\u2713" : /\d/.test(m[2]) ? m[2] : "\u2022", "text": words(said) })
            if (shown.length > 0) add({ "kind": "pictures", "list": shown })
            continue
        }
        m = /^ {0,3}> ?(.*)$/.exec(line)
        if (m) {                                             // GitHub's [!NOTE] is a word above it here
            end()
            var last = out.length > 0 ? out[out.length - 1] : null, note = /^\[!(\w+)\]\s*$/.exec(m[1]), q = note ? "<b>" + note[1].charAt(0) + note[1].substring(1).toLowerCase() + "</b>" : words(m[1])
            if (last && last.kind === "quote" && last.at === n - 1) { last.at = n; last.text += (last.text === "" || q === "" || last.gap ? "<br>" : last.first ? "<br>" : " ") + q; last.gap = q === ""; last.first = false }
            else add({ "kind": "quote", "text": q, "at": n, "gap": false, "first": !!note })
            continue
        }
        if (line.indexOf("|") >= 0 && n + 1 < lines.length && /^[\s|:-]*-[\s|:-]*$/.test(lines[n + 1]) && lines[n + 1].indexOf("|") >= 0) {
            end()
            var head = cells(line), many = head.length
            var addRow = function (list, first) {            // screenshots side by side are often put into a table
                var row = [], some = false, inIt = []
                for (var c = 0; c < many; c++) { var x = words(pull(list[c] || "", inIt)); row.push(x); some = some || x !== "" }
                if (some) add({ "kind": "row", "head": first, "cells": row })
                if (inIt.length > 0) add({ "kind": "pictures", "list": inIt })
            }
            addRow(head, true)
            for (n += 2; n < lines.length && lines[n].indexOf("|") >= 0; n++) {
                if (out.length > MOST) break
                addRow(cells(html(lines[n].substring(0, LINE))), false)
            }
            n--
            continue
        }
        text.push(line)
    }
    if (fence !== "" && code.length > 0) add({ "kind": "code", "text": code.join("\n") })
    end()
    return out
}

// ---- a changelog: its blocks, by version
// the version a heading names: "## [1.2.0] - 2026-12-28", "v1.2", "Version 1.2.0-beta"; or ""
function versionIn(raw) { var m = /(?:^|[^\w.])v?(\d+(?:\.\d+)+(?:[-+][0-9A-Za-z.\-]+)?)/i.exec(raw); return m ? m[1] : /^\s*v?(\d+)\s*$/i.test(raw) ? raw.replace(/[\sv]/gi, "") : "" }

function versions(blocks) {
    var out = [], level = 0, now = null
    for (var i = 0; i < blocks.length; i++) {
        var b = blocks[i], v = b.kind === "head" && (level === 0 || b.level <= level) ? versionIn(b.raw) : ""
        if (v !== "") { level = b.level; now = { "version": v, "title": b.raw, "blocks": [] }; out.push(now) }
        else if (b.kind === "head" && now && b.level <= level) now = null                // such as "Unreleased", or what comes after the list
        else if (now) now.blocks.push(b)
    }
    return out
}

// What is new at first sight: the version that is offered, and nothing older. If it is not in the list: the newest
function news(list, offered) {
    for (var i = 0; i < list.length; i++) if (list[i].version === offered) return [list[i]]
    return list.slice(0, 1)
}
