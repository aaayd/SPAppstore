// SPAppstore - which refresh runs, and which one is to come. Store.qml tells it what happens, and starts what "next" says.
//
//   "auto"   begun by the screen itself: leaves out what hardly changes, as the branches, if that was read today
//   "full"   the user tapped Refresh: reads everything
//   "none"
//
// There is only ever one of each. "full" does all that "auto" does, so it takes the place of an "auto" that waits, never the
// other way round; and a "full" waits for an "auto" that runs, instead of being lost.
import QtQuick 2.0

Item {
    property string running: "none"
    property string next: "auto"                  // opening the app reads the repositories

    function want(kind) {
        if (kind === "full" ? running !== "full" : next === "none") next = kind
    }
    // something else is about to take the place of the one that runs: that has to be done again
    function interrupted() { if (next !== "full") next = running === "full" ? "full" : "auto" }
    function take() { var kind = next; next = "none"; return kind }
    function started(kind) { running = kind }
    function ended() { running = "none" }
}
