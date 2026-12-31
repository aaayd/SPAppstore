// SPAppstore - the service's words for the step an installation is at, as they are shown (JobDialog, JobBanner).
.pragma library

function size(n) {
    if (n >= 1048576) return (n / 1048576).toFixed(1) + " MB"
    return Math.max(1, Math.round(n / 1024)) + " kB"
}
// of an installation. Those with "size" say how much of it is done
var INSTALLING = {
    "downloading": "Downloading", "reading": "Reading and checking the file", "verifying": "Checking the download", "keeping": "Keeping the installed version",
    "unpacking": "Unpacking", "installing": "Putting it into place", "handing over": "The unit is installing it",
    "checking the programs": "Checking the program for this car's processor", "removing": "Uninstalling"
}
var SIZED = { "downloading": true, "reading": true, "unpacking": true }
function text(phase, done, total) {
    var p = INSTALLING[phase] || "Starting"
    return total > 0 && SIZED[phase] ? p + "  " + size(done) + " of " + size(total) : p
}
// and of a refresh
var REFRESHING = {
    "checking for updates": "Looking for a newer Homebrew", "allowing internet access": "Allowing internet access", "looking for branches": "Looking for branches",
    "downloading": "Reading repositories"
}
function refreshing(phase, name) { return (REFRESHING[phase] || "Starting") + (phase === "looking for branches" && name !== "" ? " of " + name : "") }
