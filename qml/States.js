// SPAppstore - what the state of an app (core/store/state.c) means on the screen: its cards, its tile, its page and the USB stick.
//
//   sign    the picture on its button: icon-<sign>.png
//   word    what the button says, or what stands in its place
//   can     it can be installed from here
//   here    it is on this unit
.pragma library

var ALL = {
    "available": { "sign": "install", "word": "Install", "can": true, "here": false },
    "conflict":  { "sign": "install", "word": "Install", "can": true, "here": false },      // in the place of another app with its ID
    "lost":      { "sign": "install", "word": "Install", "can": true, "here": true },       // on the unit, but there is no record of it
    "update":    { "sign": "update", "word": "Update", "can": true, "here": true },
    "installed": { "sign": "done", "word": "Installed", "can": false, "here": true },
    "self":      { "sign": "done", "word": "This is Homebrew itself", "can": false, "here": true },
    "foreign":   { "sign": "blocked", "word": "On the unit already", "can": false, "here": true }
}
var OTHER = { "sign": "blocked", "word": "Not for this IHU", "can": false }

// made for other IHU versions than this one: listed, but greyed out and not to be installed
function unsupported(app) { return app.supported === false && app.state !== "self" }
function here(app) { return ALL[app.state].here }
function of(app) { var is = ALL[app.state]; return is.can && unsupported(app) ? OTHER : is }
// why it is not simply installed, or ""; ihu: this unit's version could be read
function why(app, ihu) {
    return unsupported(app) ? (ihu ? "Your IHU is not supported for this application" : "Your IHU's version could not be read, so this cannot be installed")
         : app.state === "foreign" ? "Already on the unit, not installed by Homebrew, which leaves it alone."
         : app.state === "lost" ? "Already on the unit, but Homebrew has no record of it."
         : app.state === "self" ? ALL.self.word
         : app.state === "conflict" ? "Conflicts with " + app.conflict + ", which is installed: both have the same ID." : ""
}
