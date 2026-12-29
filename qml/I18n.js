.pragma library
// SPAppstore - minimal runtime translation lookup (no C++ / Qt ABI changes).
//
// Stage 1 (this PR): static dictionary only. No existing QML, C or config file
// is modified; English stays the default and behaviour is unchanged.
//   - qml/i18n/zh.json: 636 strings translated once offline from 1.6.0 sources.
//   - qml/I18n.js: lookup helper. I18n.t(s) returns the Chinese string after
//     I18n.load("zh") and the original English otherwise or when "en" is loaded.
//
// Stage 2 (follow-up PR): import "I18n.js" as I18n in QML files and wrap visible
// strings, plus a Language row in SettingsPage calling I18n.load("zh"|"en").
// Passing an optional second QML property, e.g. I18n.t("Updates", store.uiLang),
// makes bindings re-evaluate when the language changes.
//
// Chinese word-order adjustments for concatenated sentences belong in the QML
// source (whole-sentence keys), not in this loader.
//

var dict = {};
var lang = "en";

function current() { return lang; }

function load(which) {
    lang = which === "zh" ? "zh" : "en";
    dict = {};
    if (lang === "en") return;
    try {
        var xhr = new XMLHttpRequest();
        xhr.open("GET", "i18n/" + lang + ".json", false);
        xhr.send();
        if (xhr.status === 200 || xhr.status === 0) {
            var parsed = JSON.parse(xhr.responseText);
            if (parsed && typeof parsed === "object") dict = parsed;
        }
    } catch (e) {
        dict = {}; // missing or broken translation file: fall back to English
    }
}

// _lang is unused in JS: it makes QML re-evaluate the binding on language change.
function t(s, _lang) {
    if (!s || typeof s !== "string") return s;
    var hit = dict[s];
    return typeof hit === "string" ? hit : s;
}
