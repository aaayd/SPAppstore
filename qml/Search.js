// SPAppstore - searching in what is on the screen: the Apps tab and Discover.
.pragma library

// the keyboard has no letters with accents
function plain(t) {
    return t.toLowerCase().replace(/[\u00e0-\u00e5]/g, "a").replace(/\u00e7/g, "c").replace(/[\u00e8-\u00eb]/g, "e").replace(/[\u00ec-\u00ef]/g, "i")
            .replace(/\u00f1/g, "n").replace(/[\u00f2-\u00f6\u00f8]/g, "o").replace(/[\u00f9-\u00fc]/g, "u").replace(/\u00df/g, "ss")
}
// what "fits" looks for and in, made ready: for lists that are searched again with every key
function words(t) { return plain(t.trim()).split(" ") }
function ids(id) { return id ? plain(id) + " " + plain(id).replace(/^0x0+/, "0x") : "" }
// every word has to be somewhere in the text, or in the package ID ("0x00000301"), if there is one: with its zeros or
// without. A word of one or two letters is not looked for in the ID, where it would be in nearly every one.
function fits(words, text, id) {
    return among(plain(words).split(" "), plain(text), ids(id))
}
function among(w, where, ids) {
    for (var i = 0; i < w.length; i++) if (where.indexOf(w[i]) < 0 && (w[i].length < 3 || ids.indexOf(w[i]) < 0)) return false
    return true
}
