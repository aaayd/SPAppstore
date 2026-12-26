// SPAppstore - the service's words for the step an installation is at, as they are shown (JobDialog, JobBanner).
.pragma library

function size(n) {
    if (n >= 1048576) return (n / 1048576).toFixed(1) + " MB"
    return Math.max(1, Math.round(n / 1024)) + " kB"
}
function text(phase, done, total) {
    var p = phase === "downloading" ? "Downloading" : phase === "verifying" ? "Checking the download"
          : phase === "reading" ? "Reading and checking the file" : phase === "keeping" ? "Keeping the installed version"
          : phase === "unpacking" ? "Unpacking" : phase === "installing" ? "Putting it into place"
          : phase === "handing over" ? "The unit is installing it"
          : phase === "removing" ? "Uninstalling" : "Starting"
    if (total > 0 && (phase === "downloading" || phase === "reading" || phase === "unpacking")) p += "  " + size(done) + " of " + size(total)
    return p
}
